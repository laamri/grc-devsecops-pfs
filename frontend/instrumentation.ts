export async function register() {
  if (
    process.env.NEXT_RUNTIME === "nodejs" &&
    process.env.PFS_METRICS_ENABLED === "true"
  ) {
    const { startMetricsServer } = await import("./instrumentation.node");
    await startMetricsServer();
  }
}
