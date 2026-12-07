# Licensing & data hygiene

Read this before redistributing anything or committing files.

## Mixed, restrictive licensing

| Content | License | Implication |
|---|---|---|
| Repo code, training code, Studio, build scripts | Apache-2.0 | keep attribution |
| 3D models / meshes (MJCF assets, STL) | **CC BY-NC-SA** | non-commercial, share-alike, attribution |
| Onboard motion models (walk/sit/stand/roll/…) + kissqy console | author's **personal non-commercial** (NOT open source) | no redistribution with paid products/services; commercial use needs written permission |
| Replica SD image | personal non-commercial | free for personal replica only; not for distribution with a paid product |

`NOTICE.md` is the authoritative attribution/license map; model terms also in `software/image/overlay/usr/share/doc/microduck/模型说明.txt`. The project is unaffiliated with and unendorsed by Pollen Robotics. Luwu Dynamics 1910_m6.json params are Apache-2.0 (borrowed, not self-identified); Rhoban BAM Apache-2.0.

## What must NOT go into Git

- Secrets: WiFi psk/SSID credentials, SSH/private keys, tokens, cloud keys.
- Large binaries: checkpoints (`*.pt`), ONNX collections, SD images (`*.img`), videos, archives.
- Private board backups and per-robot calibration dumps.

Keep these local (e.g. `Microduck-Lab/backups/`, `macos-training/logs/`, `deploy-logs/`). Training `logs/` and checkpoints are already local-only. Source code, reward functions, training params, and experiment records (small text/JSON) DO belong in Git.

## Repo conventions

- Record real-machine conclusions honestly, positive or negative (`调试记录.md`, `踩坑记录.md`, `构建日志.md`, `docs/`). Don't present a sim result or an unverified model as real-verified.
- Prefer upstream ready-made assets over rewriting; keep patches small and on clear branches; confirm where a parameter actually takes effect (toml vs model package vs servo EEPROM/RAM) before changing it.