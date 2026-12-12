# duzy-robot

Our team's workspace for **Challenge 3: switchgear kitting** at the Forgis × NVIDIA Physical AI Hackathon. A robot
kits DIN-rail terminal blocks by colour and rejects defective ones. The brief is in
[`docs/kitting_description.md`](docs/kitting_description.md).

Our cell is a **UFactory 850** (cell 3). We drive it from a laptop through the ForgisX cell API
([ForgisX/Hackathon-NvidiaxForgis-CellsAPI](https://github.com/ForgisX/Hackathon-NvidiaxForgis-CellsAPI)), which is
included here as a git submodule.

## Install

### Requirements

- Python 3.10 or newer
- git
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- The event Wi-Fi, to reach the cell

### 1. Clone, with the submodule

```bash
git clone --recurse-submodules https://github.com/alfredowh/duzy-robot
cd duzy-robot
```

If you cloned without `--recurse-submodules`, the `Hackathon-NvidiaxForgis-CellsAPI/` folder is empty. Fetch it with:

```bash
git submodule update --init
```

### 2. Install the cell API

```bash
cd Hackathon-NvidiaxForgis-CellsAPI
uv venv .venv --python 3.10
uv pip install --python .venv/bin/python -e ".[images]"
```

With plain pip instead:

```bash
cd Hackathon-NvidiaxForgis-CellsAPI
python3 -m venv .venv
.venv/bin/pip install -e ".[images]"
```

`[images]` adds numpy and opencv, which you need to get camera frames as arrays. `-e` installs the submodule's
code in place, so pulling a newer version needs no reinstall.

### 3. Check the cell

This only reads from the cell. **It moves nothing.**

```bash
.venv/bin/python examples/check_cell.py --host 192.168.252.29 --token <team token>
```

| | |
| --- | --- |
| Cell gateway | `192.168.252.29`, port `5560` |
| Robot | UFactory 850 |
| Token | from the organisers; not stored in this repo |

`wrong token` means the cell is reachable and only the token is wrong. `isn't reachable` means the laptop isn't on
the event Wi-Fi or the cell isn't running.

### 4. First motion

```bash
.venv/bin/python examples/first_steps.py --host 192.168.252.29 --token <team token>
```

It moves the last wrist joint 5° and back, then opens and closes the gripper, each after you type `go`.
**Have someone standing at the emergency stop** the first time, and whenever a program moves the arm in a new
way. Start slow (`speed=0.1`). `cell.stop()` stops the arm at any time.

The other examples, in the order you'll use them (`check_cell` → `first_steps` → `record_freedrive` →
`read_episode` → `policy_loop`), are described in the
[submodule's README](Hackathon-NvidiaxForgis-CellsAPI/README.md) and at
[cell-api.readthedocs.io](https://cell-api.readthedocs.io).

## GPU instance (NVIDIA Brev)

From the organizers' setup doc. Steps 1–4 are for the team captain; they are all in the [Brev console](https://brev.nvidia.com).

1. Sign up at brev.nvidia.com with your email.
2. **Billing** tab → scroll down → **Redeem Code** → enter the team coupon → **Redeem**.
3. **Team** tab → **Generate Invite Link** (choose *Admin* for org-level access) → send it to teammates. Links expire after 7 days; generate a new one if needed.
4. Create the GPU instance under **Compute**.
5. To share the instance (teammates must have joined the org first):
   - SSH: **Compute** → the instance → **Share SSH Access** at the bottom → add them. The instance must be running.
   - Jupyter: **HTTP Ports** → **Share** → add their username or email → **Add user**. The container must be fully built.

From a laptop, with the [Brev CLI](https://github.com/brevdev/brev-cli):

```bash
brev login
brev ls                    # list instances
brev shell <instance>      # SSH in
```

Problems: brev-support@nvidia.com

## Updating the cell API

When the organisers announce a new version:

```bash
cd Hackathon-NvidiaxForgis-CellsAPI
git pull origin main
cd ..
git add Hackathon-NvidiaxForgis-CellsAPI
git commit -m "Bump cell API"
```

Everyone else then runs `git pull && git submodule update`.

## Troubleshooting

- **`git clone` fails with `Could not resolve proxy`**: your global git config points at a corporate proxy that
  isn't reachable on this network. Skip it for one command with
  `git -c http.proxy= -c https.proxy= clone --recurse-submodules ...`, or for this repo only with
  `git config http.proxy ""` and `git config https.proxy ""`.
- **The cell refuses a call**: check `cell.capabilities()["commands"]` first. Not every robot supports every call.
  The UFactory 850 isn't listed in the cell API's own docs, so tell the organisers if a call behaves oddly.

## Layout

```
Hackathon-NvidiaxForgis-CellsAPI/   ForgisX cell API (submodule): client, examples, docs
docs/kitting_description.*          the challenge brief (original .docx and Markdown)
docs/research/                      notes on the cell API, the NVIDIA stack, defects and hardware
docs/plan/                          plan review and work packages
docs/deck/                          concept decks and the scripts that build them
docs/explainers/                    explainers (e.g. the reject threshold)
```
