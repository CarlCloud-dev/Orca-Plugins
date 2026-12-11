const { homedir } = require("node:os");
const { join } = require("node:path");
const transport = require("./usage-transport.cjs");

function bind(service, settings, accounts) {
  service.claudetteUsageResolver = (target) =>
    transport.configuredExecutable(settings.getSettings(), target);
  service.setClaudeAuthPreparationResolver((target) => {
    const executable = service.claudetteUsageResolver(target);
    if (!executable) return accounts.prepareForRateLimitFetch(target);
    const configDir = join(homedir(), ".claude");
    return {
      claudetteExecutable: executable,
      runtime: "host",
      provenance: "system",
      configDir,
      envPatch: { CLAUDE_CONFIG_DIR: configDir },
    };
  });
}

async function fetchLimits(request, native) {
  const { signal, authPreparation } = request;
  if (signal?.aborted) return native.aborted();
  const metadata = { authProvenance: "system", claudette: true };
  try {
    const { account, usage } = await transport.queryUsage({
      executable: authPreparation.claudetteExecutable,
      signal,
    });
    if (signal?.aborted) return native.aborted();
    const limits = transport.nativeWindows(usage);
    const session = native.window(limits.session, 300);
    const weekly = native.window(limits.weekly, 10080);
    const fableWeekly = native.window(limits.fable, 10080);
    if (!session && !weekly && !fableWeekly) throw new Error("Claude 未返回有效额度");
    const plan = String(account?.subscriptionType ?? "").trim().toLowerCase().replace(/^claude[ _-]+/, "");
    return {
      provider: "claude",
      session,
      weekly,
      fableWeekly,
      monthly: null,
      extraUsage: native.extra(usage.rate_limits),
      ...(["pro", "max", "team", "enterprise"].includes(plan) ? { planType: plan } : {}),
      updatedAt: Date.now(),
      error: null,
      status: "ok",
      usageMetadata: metadata,
    };
  } catch (error) {
    if (signal?.aborted) return native.aborted();
    const message = error instanceof Error && !error.code ? error.message : "Claudette 额度暂时不可用";
    return native.error("error", message, {
      ...metadata,
      failureKind: "usage-unavailable",
      attemptedSources: [],
    });
  }
}

module.exports = { bind, fetchLimits };
