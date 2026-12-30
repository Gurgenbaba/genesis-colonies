// Beta: Railway project "Genesis-Colonies", branch main. UNI1 has its own file: .railway/uni1/railway.ts
// Applied by hand only: railway config plan, read it, then railway config apply. Never --confirm-destructive.
import { defineRailway, github, postgres, project, service, volume } from "railway/iac";

export default defineRailway(() => {
  const Postgres = postgres("Postgres", { region: "europe-west4-drams3a" });
  Postgres.networking = { privateNetworkEndpoint: "postgres" };
  const genesisColoniesVolume = volume("genesis-colonies-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 5000 });
  const postgresVolume = volume("postgres-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 5000 });
  const genesisColonies = service("genesis-colonies", {
    source: github("Gurgenbaba/genesis-colonies", { branch: "main", checkSuites: false }),
    // Dockerfile build; commits that only touch docs or tests do not deploy.
    // Migrations run in scripts/docker-entrypoint.sh. Never use preDeploy (no /data volume there) and never a cron schedule.
    // Maintenance is the embedded cron: GC_EMBEDDED_CRON, see docs/RAILWAY_OPERATOR.md.
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile", watchPatterns: ["**", "!docs/**", "!.cursor/**", "!.github/**", "!tests/**", "!tools/**", "!**/*.md", "!*.md", "/CHANGELOG.md"] },
    // Restart on failure, 10 tries: that is Railway's own default, so it is not written here (a plan would list it forever).
    start: "scripts/docker-entrypoint.sh",
    healthcheck: "/healthz",
    healthcheckTimeout: 180,
    preDeploy: [],
    replicas: { "europe-west4-drams3a": 1 },
    domains: ["dev.genesis-colonies.com", "genesis-colonies.com", "www.genesis-colonies.de"],
    volumeMounts: { "/data": { ...genesisColoniesVolume, backupSchedules: ["DAILY"] } },
  });

  return project("Genesis-Colonies", {
    variables: { managed: false },
    resources: [genesisColonies, Postgres, genesisColoniesVolume, postgresVolume],
  });
});
