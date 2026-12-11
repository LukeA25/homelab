# Network Oriented Voice Assistant (NOVA, my homelab agent)

I built NOVA to connect the tools I actually use every day. I can talk to it from my phone, control the house from a kiosk, check my schedule, and ask it to help with homework, training, and budgeting. The project includes the voice client, an agent gateway with scoped tools, a background worker, a push notification service, and the self-hosted apps they work with.

NOVA runs on my own Docker host. The homelab stores its device permissions, application state, conversations, memory, and scheduled work locally. Voice and language reasoning use hosted models.

## A look at NOVA

<table>
  <tr>
    <td align="center"><strong>NOVA Voice</strong></td>
    <td align="center"><strong>Learning App Home</strong></td>
    <td align="center"><strong>Guitar App Home</strong></td>
    <td align="center"><strong>Gym App Home</strong></td>
  </tr>
  <tr>
    <td><img src="docs/media/nova-voice-transition.gif" width="210" alt="Animated transition from NOVA home to voice screen"></td>
    <td><img src="docs/media/learning-home.png" width="210" alt="Learning App home with topic of the day"></td>
    <td><img src="docs/media/guitar-home.png" width="210" alt="Guitar app home page with songs to learn today"></td>
    <td><img src="docs/media/gym-home.png" width="210" alt="Gym Home with today’s plan and the training journal navigation"></td>
  </tr>
</table>

The gallery uses a local demo with sample content.

## How NOVA works

```mermaid
flowchart LR
    Clients["NOVA Home · kiosk · Pi"] --> Gateway["Nova gateway"]
    Gateway <--> Voice["Live voice + reasoning model"]
    Gateway --> Tools["Scoped tools"]
    Tools --> Apps["Calendar · Homework · Finance · Gym · Home Assistant"]
    Gateway --> State["Local SQLite + Markdown"]
    State <--> Engine["Background engine"]
    Engine --> Notify["Web Push"]
    Notify --> Clients
    Tools --> Worker["Coding worker + approval flow"]
    Worker --> Ops["Restricted operations runner"]
```

1. **Talk.** NOVA Home opens a real-time voice session. The kiosk offers push-to-talk, and the repository includes a Raspberry Pi wake-word client. The gateway loads NOVA’s persona, a compact user profile, relevant memory, and the tools allowed on that device.
2. **Act.** The gateway validates tool inputs, checks the enrolled device’s permissions, and runs the app operation. Sensitive changes require a separate approval tied to the exact action. Tool calls and decisions go into an audit log.
3. **Remember.** The background engine reviews finished conversations, records observations with provenance, and updates a compact user model. The original conversation records and previous model versions remain available.
4. **Follow through.** Standing rules live in plain-language Markdown. The planner combines those rules with dated plans, calendar events, goals and memory, and writes concrete reminders into SQLite. The scheduler handles timing, expiry and Focus-aware delivery.

For example, “On days I say I’m going to the gym, remind me at 9 a.m. to bring creatine” is a standing rule. A dated statement about gym plans can give the planner enough evidence to schedule it without adding a calendar event. A one-off reminder with a known date and time can be scheduled directly.

## Design decisions

| Decision | Why I made it |
| --- | --- |
| Separate the voice gateway and background engine | Calendar refreshes, memory passes, and planning can run while the voice path stays responsive. |
| Keep instructions, evidence, and executable state distinct | Markdown holds persona, profile, working memory, and standing automations. SQLite holds conversations, events, and delivery state. |
| Use reasoning to interpret context and code to execute | The model resolves what a natural-language rule means for a day. Ordinary code validates the result, controls timing, and prevents repeated delivery. |
| Scope tools per device | The phone, desktop, kiosk and integrations can have different permissions. The model cannot approve its own operations. |
| Isolate the coding worker | It can contribute to the project while a separate runner owns Docker access. Protected stack changes require approval. |
| Keep deployment and recovery independent of NOVA | GitHub Actions deploys routine stacks. Critical services use a controlled rollout and can be recovered from the host over SSH. |

## Apps and interfaces

| App | What it does |
| --- | --- |
| [NOVA Home, kiosk, and TV board](apps/dashboard) | One app launcher and voice screen, kiosk controls, live service health, and a glanceable TV dashboard. |
| [Homework](apps/homework-app) | Tracks assignments and due dates, supports quick entry from Apple Shortcuts, and supplies the scheduler with completion state. |
| [Learning Grove](apps/learning-app) | Builds learning paths and runs voice lessons, with visual explanations and saved knowledge. |
| [Gym](apps/gym-app) | Tracks workouts and weekly goals, supports an offline journal, and produces weekly reviews. |
| [Finance](apps/finance-app) | Imports transactions through Plaid and tracks budgets, trends, and balances. NOVA's finance integration supports reads. |
| [Guitar](apps/guitar-app) | Organizes songs and practice material. |
| [Theology](apps/theology-app) | A workspace for theology study and notes. |

## The homelab behind NOVA

I run the apps on a Docker host at home. On my Wi-Fi, I open `nova.home.arpa` from my phone or laptop. Away from home, I reach the same private services over Tailscale. The TV and kiosk have their own views for the room, and the host also runs smart-home automation, media, and service monitoring.

### From a hostname to an app

```mermaid
flowchart LR
    LAN["Home network"] --> DNS["Pi-hole DNS for .home.arpa"]
    Remote["Remote device"] --> Tailnet["Tailscale"]
    Tailnet --> DNS
    DNS -.-> Caddy["Caddy HTTPS reverse proxy"]
    LAN --> Caddy
    Tailnet --> Caddy
    Caddy --> Auth["Nova device sign-in"]
    Caddy --> Apps["Dashboard and private apps"]
    Caddy --> Services["Home Assistant, Jellyfin, and admin services"]
```

| Layer | What it does in my setup |
| --- | --- |
| [Pi-hole](compose/pihole) | Resolves private `*.home.arpa` names and filters DNS requests. I can use memorable hostnames across clients. |
| [Tailscale](docs/nova/IMPLEMENTATION_PLAN.md) | Gives my enrolled devices a private route to the homelab when I’m away. I can also use SSH over the tailnet for recovery. |
| [Caddy](compose/caddy/Caddyfile) | Terminates HTTPS using its internal CA and sends requests to the right service. It can put several apps under the NOVA hostname or give a service its own hostname. |
| [Nova device sign-in](apps/assistant/app/authsvc.py) | Checks whether the device has access to a private app before Caddy forwards the request. Device enrollment also determines which tools the gateway exposes to NOVA. |
| [Docker Compose](compose) | Defines each service as an independent stack. Caddy reaches private app containers over a shared network. NOVA’s gateway, worker, and operations runner communicate over a separate internal network. |

### Running and operating the lab

- **Media and smart home.** [Jellyfin](compose/jellyfin) handles the media library. [Home Assistant](compose/homeassistant) handles device control, scenes, and weather data that NOVA and the dashboard can use.
- **Monitoring and administration.** [Uptime Kuma](compose/uptime-kuma) checks service health and sends state changes to NOVA. The [TV dashboard](apps/dashboard) shows service and host status alongside useful household information. [Portainer](compose/portainer) provides a separate container administration interface.
- **Deployment and recovery.** A [self-hosted GitHub Actions runner](.github/workflows/deploy.yml) deploys changed routine stacks on pushes to `main`. I apply changes to voice, sign-in, and other critical services separately so a normal app release doesn’t interrupt them. [Deployment script](scripts/deploy.sh) · [Recovery runbook](docs/nova/STATUS.md)
- **Persistent data.** Source, stack definitions, and routing rules live in git. Databases, conversation history, and TLS state stay on the host, so replacing a container preserves its data. Private environment files stay on the host as well.

## Explore the implementation

- [Master design](NOVA_MASTER_DESIGN.md) — requirements, agent behavior, and boundaries
- [Implementation plan](docs/nova/IMPLEMENTATION_PLAN.md) and [deployment status](docs/nova/STATUS.md)
- [Gateway](apps/assistant/app/main.py), [tool registry](apps/assistant/app/capabilities.yaml), and [policy dispatcher](apps/assistant/app/dispatch.py)
- [Memory engine](apps/assistant/app/engine.py), [automation planner](apps/assistant/app/automation_planner.py), and [notification delivery](apps/assistant/app/notifications.py)
- [Agent worker](apps/agent-worker), [operations runner](apps/ops-runner), and [operations policy](docs/OPERATIONS_POLICY.md)
- [Compose stacks](compose), [deployment workflow](.github/workflows/deploy.yml), and [changelog](CHANGELOG.md)

## Run and develop

Each app has its own stack under `compose/<service>/`. The shared deployment assumes a Docker host, local DNS and TLS, private environment files, and durable volumes. Start with the [Nova implementation plan](docs/nova/IMPLEMENTATION_PLAN.md) for setup order and the [status runbook](docs/nova/STATUS.md) for migration and recovery. This repository contains source and deployment configuration. Keys, private environment files, and runtime data live on the host.

For the dashboard frontend by itself:

```bash
cd apps/dashboard/frontend
npm install
npm run dev
```

The frontend development proxy targets the local dashboard API. The assistant, auth, notifications, and downstream integrations use their own services.
