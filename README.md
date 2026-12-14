# VigilForge lab images

The Linux guests that run VigilForge's hands-on lessons **inside the learner's browser**, in the [v86](https://github.com/copy/v86) x86 emulator. Nothing runs on a server: the guest boots locally in the browser tab.

This repository holds only:

- `br2-external/`: the [Buildroot](https://buildroot.org) configuration (two defconfigs, kernel configurations, root-filesystem overlays, one patch to shadow, and two package recipes: netcat-openbsd, used by the network image, and ufw, kept from v0.1.1 and not used);
- `seabios/seabios.config`: the [SeaBIOS](https://www.seabios.org) configuration v86 uses (copied from v86), for the BIOS the guest boots with;
- `.github/workflows/build.yml`: the workflow that builds both images and the BIOS on GitHub Actions and publishes them as one release;
- `measure/net/`: the browser measurement for the network image (boot time, download size, memory, `tc netem` accuracy, the lessons' mechanics), run on a release's files. Memory passes when the highest tab peak of 3 runs is at most 700 MB (it exits 1 otherwise);
- this README.

Images are never built on a laptop. Every published image comes from the workflow and carries a build attestation.

## What is in the images

Two images, from one release:

| Image | Files | Lessons | Defconfig |
|---|---|---|---|
| Linux | `vflab-vX.Y.Z.*` | users, groups, permissions, files | `vigilforge_lab_defconfig` |
| Network (since v1.2.0) | `vflab-net-vX.Y.Z.*` | Networking 3 (Wi-Fi), 5 (IPv6), 9 (OSPF), 10 (WAN) | `vigilforge_labnet_defconfig` |

### Linux image

A 32-bit (i686) Linux for the **Linux lessons** (users, groups, permissions, files), built with musl:

- BusyBox for the base system;
- GNU coreutils, so `ls -l`, `chmod`, `chown`, `stat` and `id` behave and print as on Ubuntu;
- shadow: `useradd`, `groupadd`, `usermod`, `gpasswd`, `passwd`, `su`, with `/etc/shadow` and `/etc/gshadow`. One patch (`br2-external/patches/shadow/`): `chpasswd` makes a new salt for every user, so two users with the same password get different hashes, as the lessons teach.

The kernel is built from `make tinyconfig` plus only what the guest needs (`br2-external/board/v86/linux-tiny.config`): a much smaller kernel that boots about three times faster in the emulator. Buildroot uses the full configuration saved in `linux.defconfig`. After changing `linux-tiny.config`, regenerate it with `br2-external/board/v86/make-linux-defconfig.sh <clean kernel source tree>`, which also checks that every requested option made it in. At boot only `sysctl`, `network` (loopback) and the lab's own script run; syslog, klog, crond, module loading and the random-seed script are removed (`post-build.sh`). The kernel's random generator is ready without a saved seed, which the guest could never keep anyway.

There is **no network stack tooling and no network card**: the guest cannot reach anything. A root shell opens on the first serial port. The lab's check agent listens on the second one. See `br2-external/board/v86/` for the details.

Releases up to v0.1.1 were an earlier network-lab image (iptables, ufw, netcat); its configuration is in the git history (tag `v0.1.1`).

### Network image

The Linux image plus everything for several machines on a virtual network, **still with no network card**: each "machine" is a network namespace inside the one guest, joined by veth cables and Linux bridges. Nothing can leave the browser tab.

- Tools: iproute2 (`ip`, `tc`, `ss`, `bridge`; the hardware and statistics tools are removed in `board/v86-net/post-build.sh`), nftables, tcpdump, netcat-openbsd, wireguard-tools, and BIRD 2 for routing (OSPF, static, `birdc`). FRRouting was measured and left out: 15 MB compressed and about 31 s to boot, against 6 MB and 7 s.
- `vf-net up FILE` builds a lab's machines and cables from a topology file (`/usr/share/vflab/topo/`, format in the script's header); `vf-net down` removes them. `vf-enter MACHINE` opens a shell inside a machine with its hostname. Both are in `/usr/local/bin`, which is on the PATH of the learner's shell and of the check channel.
- `/usr/share/vflab/office.pcap`: the Wi-Fi capture for lesson 3, generated at build time by `board/v86-net/make-office-pcap.py` (standard library only, fixed seed and timestamps) and checked against `board/v86-net/office.pcap.sha256`.
- Kernel: the Linux image's `linux-tiny.config` plus `board/v86-net/linux-net.config` (namespaces, veth, bridge with VLAN filtering, IPv6 without the `sit0` tunnel device, policy routing, nftables, `tc netem`, WireGuard), at **1000 Hz** instead of 100 so `tc netem` delays land within about 1 ms of the requested value (100 Hz added about 9 ms). Regenerate `linux.defconfig` with `board/v86-net/make-linux-net-defconfig.sh <clean kernel source tree>`; it fails if a network card driver or a tunnel device is enabled, and the workflow checks the built kernel again.

## Driving the guest (lab authors)

Both images open a root shell on the first serial port (the learner's terminal) and a check agent on the second: a non-echoing root shell that prints `VF-READY` once the guest is up. The page sends setup and check scripts there.

- **Line length:** the serial tty cuts an input line at about **4 KB** (4095 bytes, the kernel's line-discipline buffer). Send anything longer in pieces, or as a file written over several lines. VigilForge sends each script base64-encoded on one line and caps scripts at 2000 characters for that reason (`apps/lessons/linux_lab.py`).
- **PATH:** the check agent puts `/usr/local/bin` first, like the learner's login shell, so checks can call `vf-net` and `vf-enter` by name.
- Frame each command's output with markers you choose at run time, e.g. `printf '@@%s\n' B1; ( your commands ) 2>&1; printf '@@%s:%s\n' E1 $?`, and end every command with a newline: a here-document's terminator must be alone on its line.

## Release assets

Each release `vX.Y.Z` has, for the Linux image (`vflab-vX.Y.Z*`) and, from v1.2.0, the same files for the network image (`vflab-net-vX.Y.Z*`):

| File | What |
|---|---|
| `vflab-vX.Y.Z.bzImage` | Linux kernel (lz4) |
| `vflab-vX.Y.Z.cpio` | Root filesystem, loaded by v86 as the initrd (uncompressed: the web server compresses it) |
| `vflab-vX.Y.Z-seabios.bin`, `vflab-vX.Y.Z-vgabios.bin` | SeaBIOS 1.16.2 BIOS and VGA BIOS, built with `seabios/seabios.config` (one BIOS for both images) |
| `vflab-vX.Y.Z-seabios-source.tar` | SeaBIOS corresponding source: the release tarball and the configuration |
| `vflab-vX.Y.Z-manifest.csv` | Every package in the image with its version and licence (Buildroot `legal-info` manifest) |
| `vflab-vX.Y.Z-legal-info.tar` | `make legal-info` output: licence texts and the complete corresponding source code, with patches |
| `SHA256SUMS` | SHA-256 of every file above |

### Verify a download

```sh
sha256sum -c SHA256SUMS
gh attestation verify vflab-vX.Y.Z.bzImage --repo Vigil-Forge/lab-images
gh attestation verify vflab-vX.Y.Z.cpio    --repo Vigil-Forge/lab-images
```

The attestation is signed (Sigstore, keyless). It proves the file was built by this repository's `build` workflow, and it names the commit it was built from.

VigilForge pins the SHA-256 of the exact release assets it serves, so a changed file is refused.

## Licences

The image is a collection of separate programs, each under its own licence. The authoritative list is the release's `manifest.csv`. The main ones:

- Linux kernel, BusyBox: **GPL-2.0** (some parts GPL-2.0+)
- GNU coreutils: **GPL-3.0+**
- shadow: **BSD-3-Clause**
- SeaBIOS: **LGPL-3.0**
- musl: **MIT**
- GCC runtime library (libgcc): **GPL-3.0 with the GCC Runtime Library Exception**
- Network image also: iproute2, nftables, wireguard-tools: **GPL-2.0**; BIRD: **GPL-2.0+**; tcpdump, libpcap: **BSD-3-Clause**; netcat-openbsd: **BSD**; readline (birdc): **GPL-3.0+**

**Source code:** for every release, the complete corresponding source code of all the software in the image is in that release's `vflab-vX.Y.Z-legal-info.tar`, under `sources/` (target packages) and `host-sources/` (build tools). The BIOS source is in `vflab-vX.Y.Z-seabios-source.tar`. It sits next to the binaries, from the same build. It stays published for as long as the release does.

**This repository's own files** (the Buildroot configuration, overlay scripts, package recipes and workflow) are released under **GPL-2.0-or-later**, like Buildroot itself. The exceptions are `br2-external/package/netcat-openbsd-musl/b64_ntop.c` (BSD-3-Clause, like netcat-openbsd) and `seabios/seabios.config` (from v86, BSD-2-Clause).

## Rebuild it yourself

On Ubuntu 24.04 (x86-64), with about 25 GB free. The workflow runs the same steps.

```sh
sudo apt-get install -y build-essential bc bison cpio file flex libssl-dev libelf-dev \
  patch perl python3 rsync unzip wget git

git clone https://github.com/Vigil-Forge/lab-images && cd lab-images
git checkout vX.Y.Z                      # the release to reproduce

BR_VERSION=2026.08.2
curl -fsSLO "https://buildroot.org/downloads/buildroot-${BR_VERSION}.tar.xz"
echo "bc9497c8e3a734c277e541e2f7fcf9a6275dc92f75bd2f753b05981c54be8705  buildroot-${BR_VERSION}.tar.xz" | sha256sum -c -
tar -xJf "buildroot-${BR_VERSION}.tar.xz"

make -C "buildroot-${BR_VERSION}" O="$PWD/out" BR2_EXTERNAL="$PWD/br2-external" vigilforge_lab_defconfig
# (network image: vigilforge_labnet_defconfig, in another O= directory)
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
make -C out BR2_JLEVEL="$(nproc)"        # about 1-2 hours; on low-memory machines use a smaller BR2_JLEVEL
make -C out legal-info

sha256sum out/images/bzImage out/images/rootfs.cpio

# The BIOS: from the SeaBIOS release tarball, outside the git checkout
# (its version script reads `git describe`), with EXTRAVERSION set.
cd /tmp && curl -fsSLO https://www.seabios.org/downloads/seabios-1.16.2.tar.gz
echo "efa8d529442ad168056f94ac6666b1b3543c62ff7af6d9e020561f4d0e32f959  seabios-1.16.2.tar.gz" | sha256sum -c -
tar -xzf seabios-1.16.2.tar.gz && cp "$OLDPWD/seabios/seabios.config" seabios-1.16.2/.config
make -C seabios-1.16.2 olddefconfig && make -C seabios-1.16.2 EXTRAVERSION=-vigilforge
sha256sum seabios-1.16.2/out/bios.bin seabios-1.16.2/out/vgabios.bin
```

The configuration sets `BR2_REPRODUCIBLE=y`, and timestamps come from the commit date (`SOURCE_DATE_EPOCH`). The intent is that the same commit, Buildroot version and host give the same bytes as the release. If yours differ, please open an issue with your `sha256sum` output and host details.

## Publishing a release (maintainers)

Go to **Actions → build → Run workflow**, enter a new tag `vX.Y.Z`, mode `release`.

Then prove it is reproducible: run the workflow again with the same tag and mode `verify`. It rebuilds the release's commit and fails unless every file is byte-identical to the published one. Mode `test` builds without publishing (the files are a workflow artifact for 3 days).

- The `build` job runs with read-only permissions.
- The `release` job is the only one that can write: it verifies the checksums, creates the tag at the commit it built, creates the attestation, then the release.
- The workflow uses no secrets, and every action is pinned to a full commit SHA. Dependabot proposes updates.

`main` is protected: changes go through pull requests, and force-pushes are blocked.

### Release protection

Three settings guard what the app pins. They live in the repository settings, not in the workflow, so a pull request can't turn them off:

- **Environment `release`** (Settings → Environments): the `release` job waits for a required reviewer (no self-review block, no admin bypass), and only `main` may deploy to it. The job also stops if it was not started from `main`.
- **Tag ruleset** (Settings → Rules → Rulesets), kept as JSON in `.github/rulesets/release-tags-locked.json`: nobody, admins included, may move (update, force-push) or delete a `v*` tag. A published version always points at the commit it was built from, which is what `verify` rebuilds. To apply or restore it: `gh api repos/Vigil-Forge/lab-images/rulesets --method POST --input .github/rulesets/release-tags-locked.json`.
- **Tag creation is not restricted.** GitHub refuses GitHub Actions as a bypass actor for this repository (HTTP 422), so a "only Actions creates `v*`" ruleset is not possible. Instead, a `release` run fails early if its tag already exists, and the `release` job creates the tag itself through the API at the commit it built (refused with 422 if the tag appeared meanwhile) before `gh release create --verify-tag`, which never creates a tag. If a step after the tag fails, that version is used up (the tag is locked): release the next one. Tag authenticity therefore relies on three things together:
  1. the **build-provenance attestation**: `gh attestation verify` proves a file was built by this workflow, from which commit;
  2. the **sha256 pin** in the VigilForge app: it serves only the exact files it pinned, whatever a tag points at later;
  3. the **locked tags**: once published, a tag can't be moved or deleted.
- `verify` and `test` never enter the environment and only read (`contents: read`).

**Approving a release.** The run waits with *Review deployments*. Before approving, open the run and check, in its title and its *Summary*:

1. the title reads `release vX.Y.Z from main`: the version you meant, from `main`;
2. *Commit built* is the head of `main` you reviewed (`git ls-remote origin main`);
3. the Buildroot and SeaBIOS versions are the expected ones.

Then *Review deployments* → tick `release` → *Approve and deploy*. If anything differs, *Reject*: nothing is published.
