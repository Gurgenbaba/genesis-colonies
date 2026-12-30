// UNI1: Railway project "Genesis-Colonies-U2", branch u2/staging-runtime. Beta: .railway/railway.ts
// Only with that project linked: railway config plan --file .railway/uni1/railway.ts, read it, then apply. Never --confirm-destructive.
import { defineRailway, github, postgres, project, service, volume } from "railway/iac";

export default defineRailway(() => {
  const Postgres = postgres("Postgres", { region: "europe-west4-drams3a" });
  Postgres.networking = { privateNetworkEndpoint: "postgres" };
  const postgresVolume = volume("postgres-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 50000 });
  const genesisColoniesU2 = service("genesis-colonies-u2", {
    source: github("Gurgenbaba/genesis-colonies", { branch: "u2/staging-runtime", checkSuites: true }),
    // Dockerfile build; commits that only touch docs or tests do not deploy.
    // Migrations run in scripts/docker-entrypoint.sh. Never use preDeploy (no /data volume there) and never a cron schedule.
    // Maintenance is the embedded cron: GC_EMBEDDED_CRON, see docs/RAILWAY_OPERATOR.md.
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile", watchPatterns: ["**", "!docs/**", "!.cursor/**", "!.github/**", "!tests/**", "!tools/**", "!**/*.md", "!*.md", "/CHANGELOG.md"] },
    start: "scripts/docker-entrypoint.sh",
    healthcheck: "/healthz",
    healthcheckTimeout: 180,
    replicas: { "europe-west4-drams3a": 1 },
    domains: ["uni1.genesis-colonies.com"],
  });

  return project("Genesis-Colonies-U2", {
    variables: { managed: false },
    resources: [genesisColoniesU2, Postgres, postgresVolume],
  });
});
