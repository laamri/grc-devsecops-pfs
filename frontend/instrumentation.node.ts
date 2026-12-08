import { createServer } from "node:http";
import { Registry, collectDefaultMetrics } from "prom-client";

let startup: Promise<void> | undefined;

export function startMetricsServer(): Promise<void> {
  if (startup) return startup;

  const registry = new Registry();
  collectDefaultMetrics({ register: registry });

  const server = createServer(async (req, res) => {
    if (req.method !== "GET" || req.url !== "/metrics") {
      res.writeHead(404);
      res.end();
      return;
    }

    try {
      const metrics = await registry.metrics();
      res.writeHead(200, { "Content-Type": registry.contentType });
      res.end(metrics);
    } catch {
      res.writeHead(500);
      res.end("Metrics collection failed");
    }
  });

  startup = new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(9464, "0.0.0.0", () => {
      console.log("Metrics server listening on port 9464");
      resolve();
    });
  });

  return startup;
}
