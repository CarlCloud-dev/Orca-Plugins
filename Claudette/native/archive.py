"""Version-specific Orca desktop adapter. Only the packaged ASAR is replaced."""

import hashlib
import json
import struct
import subprocess
from pathlib import Path


VERSION = "1.4.304"
ORIGINAL = "c3c1e6fe3001f0ce58974d392cf4377ead9ef66491d9d553d8c043fd55d7581f"
CHUNKS = "out/main/chunks/"
BACKEND = CHUNKS + "packed-backend-WJpdZcSR.js"
ASSETS = "out/renderer/assets/"
NATIVE = Path(__file__).resolve().parent
ADAPTER = "claudette-rate-limits.cjs"
TRANSPORT = "usage-transport.cjs"
FUSE_SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"

# Only the active Claude channel may use Claudette. Inactive account and
# account-switch checks must still honor the separate OAuth preference.
FETCH_GUARDS = (
    "this.isClaudeOAuthUsageEnabled()?this.withFetchingStatus(e,`claude`)",
    "resolveClaudeFetchApply(e,t){if(!this.isClaudeOAuthUsageEnabled())",
    "oe=D||!this.isClaudeOAuthUsageEnabled()",
    "let a=this.isClaudeOAuthUsageEnabled(),o=this.claudeFetchTarget",
    "this.rememberClaudeAuthSnapshot(c,s,o),!a||!this.isClaudeOAuthUsageEnabled()",
    "CKr(this.state,e=>this.isProviderActiveForPolling(e),this.isClaudeOAuthUsageEnabled())",
    "e!==`claude`||this.isClaudeOAuthUsageEnabled()",
    "requestUsageReading(e,t={}){if(e===`claude`&&!this.isClaudeOAuthUsageEnabled())",
)

# The native provider ID and account actions stay under Claude. Label only
# readings supplied by this adapter, after the React compiler's provider cache.
RENDERER = {
    "StatusBar-BAux5QpG.js": [
        ("t[16]=u);let f=u,p;", 't[16]=u);let f=n.usageMetadata?.claudette?"Claudette":u,p;'),
    ],
    "provider-usage-panel-DT_pe6jX.js": [
        ("t[6]=D);let O=D;", 't[6]=D);let O=n.usageMetadata?.claudette?"Claudette":D;'),
    ],
    "ClaudeSwitcherMenu-qBe4aQ9X.js": [
        ("function ht(e,t,n,r){let i=B(e.provider);",
         'function ht(e,t,n,r){let i=e.usageMetadata?.claudette?"Claudette":B(e.provider);'),
        ("providerName:B(n.provider),isRefreshing:",
         'providerName:n.usageMetadata?.claudette?"Claudette":B(n.provider),isRefreshing:'),
    ],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_electron(executable):
    binary = executable.read_bytes()
    if binary.count(FUSE_SENTINEL) != 1:
        raise ValueError("无法核对 Electron 归档策略")
    flags = binary.partition(FUSE_SENTINEL)[2][:12]
    if len(flags) < 7 or flags[0] != 1 or flags[1] < 5 or flags[6:7] != b"0":
        raise ValueError("当前 Electron 归档策略与适配版本不一致")


def entries(node, prefix=""):
    for name, item in node["files"].items():
        if "files" in item:
            yield from entries(item, prefix + name + "/")
        else:
            yield prefix + name, item


def parse(data):
    first, header_size, payload_size, length = struct.unpack_from("<4I", data)
    if first != 4 or payload_size + 4 != header_size or length > header_size - 8:
        raise ValueError("ASAR 文件头无效")
    return json.loads(data[16:16 + length]), data[8 + header_size:]


def unpack(payload, item):
    start = int(item["offset"])
    value = payload[start:start + item["size"]]
    if len(value) != item["size"] or sha(value) != item["integrity"]["hash"]:
        raise ValueError("ASAR 内部文件校验失败")
    return value


def integrity(data, block_size):
    return {
        "algorithm": "SHA256", "hash": sha(data), "blockSize": block_size,
        "blocks": [sha(data[i:i + block_size]) for i in range(0, len(data), block_size)],
    }


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Orca 源码定位不唯一或缺失：{before[:70]}")
    return text.replace(before, after, 1)


def patch_backend(text):
    for anchor in FETCH_GUARDS:
        text = replace_once(text, anchor, anchor.replace("isClaudeOAuthUsageEnabled", "isClaudeUsageFetchEnabled"))
    start = text.index("async readClaudeUsageForTarget(e,t,n){")
    end = text.index("async readCodexUsageForTarget", start)
    method = text[start:end]
    if method.count("this.isClaudeOAuthUsageEnabled()") != 3:
        raise ValueError("目标账号查询逻辑发生变化")
    text = text[:start] + method.replace(
        "this.isClaudeOAuthUsageEnabled()", "this.isClaudeUsageFetchEnabled(e)"
    ) + text[end:]
    predicate = "isClaudeOAuthUsageEnabled(){"
    text = replace_once(text, predicate, (
        "isClaudeUsageFetchEnabled(target=this.claudeFetchTarget){"
        "return Boolean(this.claudetteUsageResolver?.(target))||this.isClaudeOAuthUsageEnabled()}"
        + predicate
    ))
    text = replace_once(text, "r.setClaudeAuthPreparationResolver(e=>c.prepareForRateLimitFetch(e))",
                        f'require("./{ADAPTER}").bind(r,e,c)')
    text = replace_once(text, "async function upi(e){", (
        'async function upi(e){if(e?.authPreparation?.claudetteExecutable)'
        f'return require("./{ADAPTER}").fetchLimits(e,'
        '{window:oP,extra:Dfi,error:fP,aborted:dP});'
    ))
    return replace_once(text, "authProvenance:r.provenance,...b?{readingAccount:b}", (
        "authProvenance:r.provenance,"
        "...(i===null&&this.claudetteUsageResolver?.(this.claudeFetchTarget)?{claudette:true}:{}),"
        "...b?{readingAccount:b}"
    ))


def check_javascript(node, data, name, kind):
    result = subprocess.run(
        [node, "--check", "--input-type=" + kind], input=data,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25,
    )
    if result.returncode:
        raise ValueError(f"JavaScript 语法检查未通过：{name}")


def prepare(original, resources, node):
    if sha(original) != ORIGINAL:
        raise ValueError(f"仅支持指定的 Windows Orca {VERSION} 发行包，当前 SHA-256 不匹配")
    verify_electron(resources.parent / "Orca.exe")
    tree, payload = parse(original)
    files = dict(entries(tree))
    if json.loads(unpack(payload, files["package.json"]))["version"] != VERSION:
        raise ValueError("Orca 版本不匹配")
    replacements = {
        BACKEND: patch_backend(unpack(payload, files[BACKEND]).decode()).encode(),
        CHUNKS + ADAPTER: (NATIVE / ADAPTER).read_bytes(),
        CHUNKS + TRANSPORT: (NATIVE / TRANSPORT).read_bytes(),
    }
    chunks = tree["files"]["out"]["files"]["main"]["files"]["chunks"]["files"]
    for name in (ADAPTER, TRANSPORT):
        if name in chunks:
            raise ValueError(f"Orca 已包含同名模块：{name}")
        chunks[name] = {}
    for name, edits in RENDERER.items():
        path = ASSETS + name
        item = files[path]
        data = (resources / "app.asar.unpacked" / path).read_bytes()
        if not item.get("unpacked") or sha(data) != item["integrity"]["hash"]:
            raise ValueError(f"外部界面资源与原版不符：{name}")
        text = data.decode()
        for before, after in edits:
            text = replace_once(text, before, after)
        replacements[path] = text.encode()
        # The adapted copies now live inside this ASAR. The original loose files
        # are kept intact so a single archive swap restores the desktop client.
        del item["unpacked"]
    for name, data in replacements.items():
        check_javascript(node, data, name, "module" if name.startswith(ASSETS) else "commonjs")
    content = bytearray()
    for path, item in entries(tree):
        if path in replacements:
            data = replacements[path]
            item["integrity"] = integrity(data, item.get("integrity", {}).get("blockSize", 4194304))
        elif "offset" in item:
            data = unpack(payload, item)
        else:
            continue
        item.update(offset=str(len(content)), size=len(data))
        content.extend(data)
    header = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode()
    padded = header + b"\0" * (-len(header) % 4)
    archive = struct.pack("<4I", 4, len(padded) + 8, len(padded) + 4, len(header)) + padded + content
    checked, body = parse(archive)
    for path, item in entries(checked):
        if "offset" in item:
            data = unpack(body, item)
            if path in replacements and data != replacements[path]:
                raise ValueError(f"写入内容校验失败：{path}")
    return archive
