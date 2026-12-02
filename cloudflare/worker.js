import { DurableObject } from "cloudflare:workers";

const PORT = 8000;
const INACTIVITY_TIMEOUT_MS = 5 * 60 * 1000;

export class NoplagContainer extends DurableObject {
  starting;

  async fetch(request) {
    this.starting ??= this.startAndWaitForPort().finally(() => {
      this.starting = undefined;
    });

    await this.starting;

    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "container";

    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");

    return this.ctx.container.getTcpPort(PORT).fetch(forwarded);
  }

  async startAndWaitForPort() {
    const container = this.ctx.container;

    if (!container.running) {
      const storageKey =
        this.env.SUPABASE_SERVICE_ROLE_KEY ||
        this.env.SUPABASE_SECRET_KEY;

      const required = {
        DATABASE_URL: this.env.DATABASE_URL,
        NOPLAG_AUTH_SECRET: this.env.NOPLAG_AUTH_SECRET,
        SUPABASE_URL: this.env.SUPABASE_URL,
        SUPABASE_STORAGE_KEY: storageKey
      };

      for (const [name, value] of Object.entries(required)) {
        if (!value) {
          throw new Error(`Missing required runtime secret: ${name}`);
        }
      }

      container.start({
        image: container.images.base,
        instance: "basic",
        enableInternet: true,
        env: {
          DATABASE_URL: this.env.DATABASE_URL,
          NOPLAG_AUTH_SECRET: this.env.NOPLAG_AUTH_SECRET,
          NOPLAG_AUTH_ISSUER: this.env.NOPLAG_AUTH_ISSUER || "beenorax",
          NOPLAG_AUTH_AUDIENCE: this.env.NOPLAG_AUTH_AUDIENCE || "noplag-engine",
          SUPABASE_URL: this.env.SUPABASE_URL,
          SUPABASE_SERVICE_ROLE_KEY: storageKey,
          SUPABASE_STORAGE_BUCKET:
            this.env.SUPABASE_STORAGE_BUCKET || "noplag-documents",
          NOPLAG_LOAD_SAMPLE_CORPUS: "0"
        }
      });
    }

    await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);

    const port = container.getTcpPort(PORT);
    let lastError;

    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/health", {
          signal: AbortSignal.timeout(1000)
        });

        await response.body?.cancel();

        if (response.ok) return;

        lastError = new Error(`Health check returned ${response.status}`);
      } catch (error) {
        lastError = error;
      }

      await scheduler.wait(200);
    }

    throw new Error("Noplag API did not become ready on port 8000", {
      cause: lastError
    });
  }
}

export default {
  fetch(request, env) {
    return env.NOPLAG_CONTAINER
      .getByName("noplag-api")
      .fetch(request);
  }
};
