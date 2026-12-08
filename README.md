# VigilForge lab images

The Linux guest that runs VigilForge's hands-on lessons **inside the learner's browser**, in the [v86](https://github.com/copy/v86) x86 emulator. Nothing runs on a server: the guest boots locally in the browser tab.

This repository holds only:

- `br2-external/`: the [Buildroot](https://buildroot.org) configuration (defconfig, kernel and BusyBox fragments, two extra packages, a root-filesystem overlay);
- `.github/workflows/build.yml`: the workflow that builds the image on GitHub Actions and publishes it as a release;
- this README.

Images are never built on a laptop. Every published image comes from the workflow and carries a build attestation.

## What is in the image

A 32-bit (i686) Linux, built with musl, with BusyBox, iproute2, iptables, nftables, ufw (with the Python it needs), socat and netcat-openbsd (the `nc` Ubuntu ships). A root shell opens on the first serial port. The lab's check agent listens on the second one. See `br2-external/board/v86/` for the details.

The image contains **no Nmap**. Its licence (the NPSL) does not allow shipping it here, so port checks use `nc` and the `vf-probe` script.

## Release assets

Each release `vX.Y.Z` has:

| File | What |
|---|---|
| `vflab-vX.Y.Z.bzImage` | Linux kernel (lz4) |
| `vflab-vX.Y.Z.cpio` | Root filesystem, loaded by v86 as the initrd (uncompressed: the web server compresses it) |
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

- Linux kernel, BusyBox, iproute2, iptables, nftables, socat: **GPL-2.0** (some parts GPL-2.0+)
- ufw: **GPL-3.0**
- musl: **MIT**
- Python: **PSF-2.0**
- netcat-openbsd, libbsd: **BSD** licences
- GCC runtime libraries (libgcc, libstdc++): **GPL-3.0 with the GCC Runtime Library Exception**

**Source code:** for every release, the complete corresponding source code of all the software in the image is in that release's `vflab-vX.Y.Z-legal-info.tar`, under `sources/` (target packages) and `host-sources/` (build tools). It sits next to the binaries, from the same build. It stays published for as long as the release does.

**This repository's own files** (the Buildroot configuration, overlay scripts, package recipes and workflow) are released under **GPL-2.0-or-later**, like Buildroot itself. The exception is `br2-external/package/netcat-openbsd-musl/b64_ntop.c`, which is BSD-3-Clause like netcat-openbsd.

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
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
make -C out BR2_JLEVEL="$(nproc)"        # about 1-2 hours; on low-memory machines use a smaller BR2_JLEVEL
make -C out legal-info

sha256sum out/images/bzImage out/images/rootfs.cpio
```

The configuration sets `BR2_REPRODUCIBLE=y`, and timestamps come from the commit date (`SOURCE_DATE_EPOCH`). The intent is that the same commit, Buildroot version and host give the same bytes as the release. If yours differ, please open an issue with your `sha256sum` output and host details.

## Publishing a release (maintainers)

Go to **Actions → build → Run workflow** and enter a new tag, `vX.Y.Z`.

- The `build` job runs with read-only permissions.
- The `release` job is the only one that can write: it verifies the checksums, creates the attestation, then creates the tag and the release.
- The workflow uses no secrets, and every action is pinned to a full commit SHA. Dependabot proposes updates.

`main` is protected: changes go through pull requests, and force-pushes are blocked.
