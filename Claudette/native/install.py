"""Install or undo the Windows desktop integration while Orca is closed."""

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from archive import ORIGINAL, VERSION, parse, entries, unpack, prepare, sha


LOCAL = Path(os.environ["LOCALAPPDATA"])
ROAMING = Path(os.environ["APPDATA"]) / "orca"
RESOURCES = LOCAL / "Programs/orca/resources"
APP = RESOURCES / "app.asar"
CLAUDETTE = LOCAL / "Programs/Claudette-Windows/claudette.exe"
STATE = LOCAL / "Claudette-Windows/orca-claudette" / VERSION
BACKUP = STATE / "app.asar.original"
RECEIPT = STATE / "install.json"


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def write_atomic(path, data):
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, prefix=".claudette-")
    temp = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        if sha(temp.read_bytes()) != sha(data):
            raise ValueError(f"写入校验失败：{path.name}")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def find_node():
    for base in (Path(os.environ["ProgramFiles"]), LOCAL / "Programs"):
        candidate = base / "nodejs/node.exe"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("node.exe")


def blocking_processes():
    shell = LOCAL / "Microsoft/WindowsApps/pwsh.exe"
    if not shell.is_file():
        shell = shutil.which("pwsh.exe")
    if not shell:
        raise RuntimeError("找不到 PowerShell 7，无法核对 Orca 进程。")
    script = Path(__file__).with_name("blocking-processes.ps1")
    result = subprocess.run(
        [shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", script],
        capture_output=True, timeout=20,
    )
    if result.returncode:
        raise RuntimeError("无法查询 Orca 进程，请检查 PowerShell 7 和 Windows CIM 服务。")
    return [int(pid) for pid in result.stdout.split()]


def require_closed():
    blockers = blocking_processes()
    if blockers:
        ids = ", ".join(map(str, blockers))
        raise RuntimeError(f"请保存工作并退出 Orca 桌面端。仍需退出或核对的进程 PID：{ids}")


def active_profile():
    profile = json.loads((ROAMING / "orca-profile-index.json").read_bytes())["activeProfileId"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", profile):
        raise ValueError("当前 Orca 配置名称不受支持")
    db = ROAMING / "profiles" / profile / "profile-state.db"
    if not db.is_file() or db.resolve() != db:
        raise ValueError("找不到当前配置的本地数据库")
    if db.with_name("profile-state.db.authority").read_text().strip() != "sqlite":
        raise ValueError("Orca 配置存储方式已变更")
    return profile, db


def read_documents(connection, profile):
    meta = dict(connection.execute("SELECT key,value FROM profile_state_meta"))
    if meta.get("profile_id") != profile:
        raise ValueError("配置数据库与当前用户不匹配")
    revision = int(meta["revision"])
    docs = {}
    for name in ("settings", "ui"):
        row = connection.execute(
            "SELECT payload, content_hash, revision, domain_version FROM profile_state_documents WHERE domain=?",
            (name,),
        ).fetchone()
        if not row or row[3] != 1 or row[2] > revision or sha(row[0].encode()) != row[1]:
            raise ValueError(f"配置校验失败：{name}")
        if connection.execute(
            "SELECT 1 FROM profile_state_document_parts_meta WHERE domain=?", (name,)
        ).fetchone():
            raise ValueError(f"Orca 已更改 {name} 的存储结构")
        docs[name] = json.loads(row[0])
    return revision, docs


def write_documents(connection, revision, docs, changed):
    if not changed:
        return
    stamp = int(time.time() * 1000)
    for key in changed:
        payload = json_bytes(docs[key])
        result = connection.execute(
            "UPDATE profile_state_documents SET payload=?,content_hash=?,revision=?,updated_at=? WHERE domain=?",
            (payload.decode(), sha(payload), revision + 1, stamp, key),
        )
        if result.rowcount != 1:
            raise ValueError(f"写入配置失败：{key}")
    changed_revision = connection.execute(
        "UPDATE profile_state_meta SET value=? WHERE key='revision' AND value=?",
        (str(revision + 1), str(revision)),
    )
    if changed_revision.rowcount != 1:
        raise ValueError("配置版本已变化，请重试")


def settings_plan(docs):
    settings = docs["settings"]
    if not CLAUDETTE.is_file() or not (LOCAL / "Claudette-Windows/config.toml").is_file():
        raise ValueError("请先安装 Windows Claudette 并完成远程连接配置")
    if (settings.get("activeClaudeManagedAccountIdsByRuntime") or {}).get("host") or settings.get("activeClaudeManagedAccountId"):
        raise ValueError("当前选中了 Orca 托管的 Claude 账号，请先在 Orca 选择系统默认账号")
    runtime = (settings.get("localWindowsRuntimeDefault") or {}).get("kind")
    if runtime != "windows-host" or settings.get("localAccountRuntime") == "wsl":
        raise ValueError("请先在 Orca 将本地运行环境设为 Windows 主机")
    if docs["ui"].get("statusBarVisible") is False:
        raise ValueError("请先在 Orca 打开状态栏")
    changes = {}
    command = settings.get("agentCmdOverrides", {}).get("claude")
    if command != str(CLAUDETTE):
        changes["command"] = command
    if settings.get("claudeOAuthUsageEnabled") is not False:
        changes["oauth"] = settings.get("claudeOAuthUsageEnabled")
    if "claude" in settings.get("disabledTuiAgents", []):
        changes["enableClaude"] = True
    if "claude" not in docs["ui"].get("statusBarItems", ["claude"]):
        changes["showUsage"] = True
    return changes


def edit_documents(docs, changes, restoring):
    settings = docs["settings"]
    changed = set()

    def assign(mapping, name, value):
        if value is None:
            mapping.pop(name, None)
        else:
            mapping[name] = value
        changed.add("settings")

    if "command" in changes:
        commands = settings.setdefault("agentCmdOverrides", {})
        if not restoring or commands.get("claude") == str(CLAUDETTE):
            assign(commands, "claude", changes["command"] if restoring else str(CLAUDETTE))
    if "oauth" in changes and (not restoring or settings.get("claudeOAuthUsageEnabled") is False):
        assign(settings, "claudeOAuthUsageEnabled", changes["oauth"] if restoring else False)

    for flag, domain, field, value, add in (
        ("enableClaude", "settings", "disabledTuiAgents", "claude", False),
        ("showUsage", "ui", "statusBarItems", "claude", True),
    ):
        if not changes.get(flag):
            continue
        items = docs[domain].setdefault(field, [])
        if not isinstance(items, list):
            raise ValueError(f"无效的列表字段：{field}")
        want = add != restoring
        if (value in items) == want:
            continue
        if want:
            items.insert(0, value)
        else:
            items.remove(value)
        changed.add(domain)
    return changed


def status():
    profile, db = active_profile()
    data = APP.read_bytes()
    tree, body = parse(data)
    package = json.loads(unpack(body, dict(entries(tree))["package.json"]))
    print("Orca", package["version"], " / ", profile)
    print("Python", sys.executable)
    print("Node.js", find_node() or "未找到")
    blockers = blocking_processes()
    print("进程检查", f"请核对 PID {blockers}" if blockers else "通过")
    print("当前归档 SHA-256", sha(data))
    print("原版匹配", sha(data) == ORIGINAL)
    print("已安装本适配", RECEIPT.exists() and sha(data) == json.loads(RECEIPT.read_bytes())["patched"])
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
        _, docs = read_documents(connection, profile)
    labels = {
        "command": "将 Claude 命令指向 Claudette",
        "oauth": "关闭本地 Claude OAuth 轮询",
        "enableClaude": "启用 Claude 入口",
        "showUsage": "在底栏显示 Claude 额度",
    }
    print("需要调整的配置", "、".join(labels[key] for key in settings_plan(docs)) or "无")


def modify(restoring):
    require_closed()
    profile, db = active_profile()
    if APP.resolve(strict=True) != APP or STATE.resolve() != STATE:
        raise ValueError("安装目录存在路径重定向，请检查 Orca 安装位置")
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, timeout=3)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        revision, docs = read_documents(connection, profile)
        before = APP.read_bytes()
        current = sha(before)
        receipt = json.loads(RECEIPT.read_bytes()) if RECEIPT.is_file() else None
        if receipt:
            if receipt["profile"] != profile or receipt["original"] != ORIGINAL:
                raise ValueError("恢复记录与当前配置或版本不匹配")
            if current not in {ORIGINAL, receipt["patched"]}:
                raise ValueError("Orca 已升级或被其他工具修改，已停止以保护当前安装")
        elif restoring:
            if current == ORIGINAL:
                print("当前为原版，没有待恢复的操作。")
                return
            raise ValueError("没有可核实的安装记录")
        elif current != ORIGINAL:
            raise ValueError(f"只支持指定 Windows Orca {VERSION} 原版，已停止安装")

        if receipt or BACKUP.exists():
            original = BACKUP.read_bytes()
            if sha(original) != ORIGINAL:
                raise ValueError("原版备份校验失败")
        else:
            original = before

        if restoring:
            target = original
            changes = receipt["changes"]
        else:
            changes = settings_plan(docs)
            node = find_node()
            if not node:
                raise ValueError("安装前需要 Node.js 进行脚本语法校验")
            target = prepare(original, RESOURCES, node)
            if receipt:
                if receipt["patched"] != sha(target):
                    raise ValueError("适配代码已变更，请先用原安装记录恢复，再安装新版")
                if any(k not in receipt["changes"] or receipt["changes"][k] != v for k, v in changes.items()):
                    raise ValueError("安装后相关设置已改变，请先恢复原适配再安装")
            else:
                STATE.mkdir(parents=True, exist_ok=True)
                if not BACKUP.exists():
                    write_atomic(BACKUP, original)
                if sha(BACKUP.read_bytes()) != ORIGINAL:
                    raise ValueError("无法确认原版备份完整性")
                write_atomic(RECEIPT, json_bytes({
                    "profile": profile, "original": ORIGINAL, "patched": sha(target), "changes": changes,
                }))

        changed = edit_documents(docs, changes, restoring)
        write_documents(connection, revision, docs, changed)
        if changed:
            new_revision, result = read_documents(connection, profile)
            if new_revision != revision + 1 or result != docs:
                raise ValueError("配置写入后校验失败")
        require_closed()
        if active_profile() != (profile, db) or sha(APP.read_bytes()) != current:
            raise ValueError("操作过程中 Orca 或活动配置发生变化，已停止")
        swapped = False
        try:
            if current != sha(target):
                write_atomic(APP, target)
                swapped = True
                if sha(APP.read_bytes()) != sha(target):
                    raise ValueError("归档替换后校验失败")
            connection.commit()
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            if swapped and sha(APP.read_bytes()) == sha(target):
                write_atomic(APP, before)
            raise
        if restoring:
            RECEIPT.unlink()
        print("已恢复安装前的 Orca 归档及对应设置。" if restoring else "Claudette 原生适配已安装。")
        print("请打开 Orca，在原 Claude 入口新建会话并从底栏刷新用量。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("status", "install", "restore"))
    action = parser.parse_args().action
    try:
        if action == "status":
            status()
        else:
            modify(action == "restore")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        print("操作未完成：", error, file=sys.stderr)
        sys.exit(1)
