import { defineRailway, github, postgres, project, service, volume } from "railway/iac";

export default defineRailway(() => {
  const Postgres = postgres("Postgres", { region: "europe-west4-drams3a" });
  Postgres.networking = { privateNetworkEndpoint: "postgres" };
  const genesisColoniesVolume = volume("genesis-colonies-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 5000 });
  const postgresVolume = volume("postgres-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "europe-west4-drams3a", sizeMB: 5000 });
  const genesisColonies = service("genesis-colonies", {
    source: github("Gurgenbaba/genesis-colonies", { branch: "main", checkSuites: false }),
    // Same values as railway.toml: Dockerfile build, no deploy for docs or tests only.
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile", watchPatterns: ["**", "!docs/**", "!.cursor/**", "!.github/**", "!tests/**", "!tools/**", "!**/*.md", "!*.md", "/CHANGELOG.md"] },
    deploy: { restartPolicyType: "ON_FAILURE", restartPolicyMaxRetries: 10 },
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
