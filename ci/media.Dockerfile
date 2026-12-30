# Only the toolchains are cached. The launcher streams source into a fresh /work.
FROM docker.io/library/ubuntu:24.04 AS ubuntu
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    clang-19 binutils libc6-dev pkg-config python3 python3-numpy ffmpeg \
    libfreetype-dev libharfbuzz-dev libfontconfig-dev fonts-dejavu-core \
    xvfb openbox libxcb1-dev libxcb-randr0-dev libxcb-xtest0 libwayland-dev libpipewire-0.3-dev \
    && rm -rf /var/lib/apt/lists/*
ENV PATH="/usr/lib/llvm-19/bin:${PATH}"
RUN install -d -o 1000 -g 1000 /home/ci /work
ENV HOME=/home/ci
USER 1000:1000
WORKDIR /work

FROM docker.io/library/archlinux:latest AS arch
# Sway cannot request realtime scheduling in the isolated test container.
# The x64 translator cannot load pacman's nested syscall filter. Keep Docker's
# default seccomp profile, package signatures and the separate download user.
RUN --mount=type=cache,id=crimson-arch-pkgs,target=/var/cache/pacman/pkg,sharing=locked \
    pacman -Syu --disable-sandbox-syscalls --noconfirm --needed clang gcc dbus ffmpeg glib2 libcap libxcb \
    pipewire python sway swaybg wayland wireplumber xdg-desktop-portal xdg-desktop-portal-wlr \
    && if [ -n "$(getcap /usr/bin/sway)" ]; then setcap -r /usr/bin/sway; fi \
    && useradd --uid 1000 --user-group --home-dir /home/ci ci
RUN install -d -o 1000 -g 1000 /home/ci /work
ENV HOME=/home/ci
USER 1000:1000
WORKDIR /work
