# Patch Management Agent

AI-assisted patch management for Debian fleets: inventory, security update prioritization, human approval, and canary rollout.

Part of **IDK (Intelligent Deployment Kit)**; this repository is the patch management agent.

**Implementation**

```text
Implementation    [████████████████████] 100%  code, tests, docs, CI, Docker
```

The sprint bars below track recorded acceptance and move only with evidence in plan.md.

<!-- sprint-progress:start -->
**Sprint progress**

```text
Sprint 1  Lab & trusted evidence  [████████████████████] 100%  5/5 full checkpoints
Sprint 2  Assessment & readiness  [████████████████████] 100%  5/5 full checkpoints
Sprint 3  Canary & recovery       [████████████████████] 100%  5/5 full checkpoints
Sprint 4  Fleet & delivery        [████████████████████] 100%  5/5 full checkpoints
```

Verified checkpoints and substeps · [Criteria and evidence](plan.md#5-sprint-progress).
<!-- sprint-progress:end -->

**Live verification**

```text
Live verification [████████████████████] 100%  recorded lab evidence
```

ESTIN Conduite de projet, 2026–2027. Supervisors: Pr. SEBAA Abderrazak and Dr. MANSOUR Abdelaziz.

For any addition, fix, or modification, create your own branch and open a PR to `main`. Merge when checks pass and conflicts are resolved, or ask a maintainer to merge. No direct pushes to `main`.

For more details, check the [details file](detailes.md).

[Setup](SETUP.md) · [Full configuration guide](README-FULL.md) · [Agent delivery](docs/AGENT_DELIVERY.md) · [Noyau integration](docs/noyau-integration.md) · [Team plan](plan.md)

## License

Educational Use License: educational and non-commercial use is permitted,
including hosting in the ESTIN Noyau platform. Commercial exploitation
(sale, commercial hosting, integration into a commercial product) requires
the prior written permission of all six authors. See [LICENSE](LICENSE).

Run the agent

    docker build -t patch-management-agent .
    docker run -d -p 9000:9000 -e NOYAU_URL=http://host.docker.internal:8000 patch-management-agent
    curl http://localhost:9000/health

Submit it to the Noyau

    python scripts/submit_agent.py --kernel http://localhost:8000 --base-url http://localhost:9000

Expected: HTTP 200 and "in_review"; the teacher certifies it in /admin.
Details: [docs/noyau-integration.md](docs/noyau-integration.md)

![Project architecture](architecture-black.svg)
