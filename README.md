# workstation

A profile-based bootstrap for a Fedora machine. One public repo describes the tools and settings. A private overlay, when you have one, adds anything that should not be published.

A fresh checkout applies the `base` profile unless `PROFILES` or `~/.config/workstation/machine.env` selects others.

## Layout on disk

Checkouts follow the remote they came from:

```text
~/git/public/github.com/<owner>/<repo>
~/git/private/github.com/<owner>/<repo>
~/git/private/customers/<customer>/<repo>
```

This repo is the public workstation bootstrap, so its path is `~/git/public/github.com/hhellbusch/workstation`.

## Profiles

Pass a comma-separated list. Each name is a file in `profiles/`.

| Profile | Use |
|---|---|
| `base` | Every machine, on any desktop. Shell, git, editors, Firefox, KeePassXC, Zoom, jq and yq. |
| `gnome` | GNOME desktops. Dark style, Ptyxis, night light, break reminders, the Adwaita wallpaper, and Print opening Flameshot. |
| `cinnamon` | Cinnamon desktops. Mint-Y dark orange theme, one panel on top, flat mouse, fast key repeat, and Print opening Flameshot. |
| `agents` | The coding agents Claude Code, pi, and herdr, with gh, Node.js for pi, and ShellCheck for this repo's checks. Claude Code opens in its fullscreen view. No accounts or model providers. |
| `work` | OpenShift client, Helm, Kustomize, Buildah, Skopeo, Podman, Google Cloud CLI, act for this repo's workflow, and the Vertex model watch. |
| `ai` | Local model inference. Empty so far. |
| `gaming` | Steam and related desktop tools. Cluster CLIs stay out of this profile. Empty so far. |
| `laptop` | GNOME laptops, with `gnome`. Touchpad, top bar, AC versus battery power and sleep, a Caffeine toggle that pauses the screen lock, and HDMI audio that keeps an AV receiver awake. |

Pick one desktop profile. A GNOME setting on a Cinnamon machine, or the other way round, fails the run, because its schema is missing.

```bash
PROFILES=base,gnome,agents,work,laptop ./bootstrap.sh
```

To make that the default on one machine, copy `machine.example.env` to `~/.config/workstation/machine.env`. A `PROFILES` value in the environment wins over that file.

## What stays private

Shell settings for one machine, such as extra PATH entries, a model provider, or tokens, go in `~/.zshrc.d/*.zsh`. The managed `~/.zshrc` sources every file there, and the bootstrap never writes to that directory. Make a file that holds a secret readable only by you, with `chmod 600`.

Corporate hosts, Kerberos git configuration, and anything specific to a managed build belong in a private checkout:

```text
~/git/private/github.com/hhellbusch/workstation/overlay.yml
```

`overlay.yml` is an Ansible task file. The bootstrap includes it after the public profiles when the file exists. Set `WORKSTATION_PRIVATE` to point somewhere else. The public repo does not need that file, and it does not create it.

The overlay can set keys in app-owned JSON files the same way a profile does (see JSON settings below), by including the public task file with its own list:

```yaml
- name: Point Claude Code at the company Vertex project
  ansible.builtin.include_tasks: "{{ workstation_root }}/tasks/json_settings.yml"
  vars:
    json_settings_entries:
      - file: .claude/settings.json
        key: env.ANTHROPIC_VERTEX_PROJECT_ID
        value: example-project
```

List each key in one place only, a profile or the overlay. Two places that disagree would change the file on every run.

## Supply chain

1. Install from Fedora when Fedora ships the package. Add the package name to a profile. Each run installs the current version.
2. For anything else, add the channel URL to `lockfile.yml` and name that entry from a profile. Each run downloads that URL again. There is no pinned version or checksum.
3. A vendor installer goes in `lockfile.yml` under `installers` only when 1 and 2 do not fit. Read the script first. The bootstrap runs it once, when the tool it installs is missing, as you, without `sudo` and without a terminal. The tool updates itself after that. A vendor rpm is installed only after its signature checks out against the vendor key, pinned by fingerprint.

`kind: file` means the URL is the executable. `kind: archive` means the URL is a tarball or zip, and `source_path` is the file to copy out of it. Installed binaries land in `~/.local/bin`.

## Adding something

Fedora package, in the profile that should own it:

```yaml
packages:
  - buildah
```

Package group, without the `@` prefix:

```yaml
groups:
  - kde-desktop
```

Upstream binary: an entry in `lockfile.yml` with the channel URL, then the key in the profile:

```yaml
binaries:
  - oc
```

Vendor installer: an entry in `lockfile.yml` under `installers`, either `kind: script` with the file it `creates`, or `kind: rpm` with the `package`, signing `key`, and `fingerprint`. Then the key in the profile:

```yaml
installers:
  - herdr
```

Dotfile: put the file under `files/home/` using the path it should have in the home directory, then list that path. Each run copies it again.

```yaml
dotfiles:
  - .gitconfig
```

Seed file: same layout under `files/home/`, for a config the app rewrites. It is copied only when missing, so later runs leave your changes alone.

```yaml
seed_files:
  - .pi/agent/settings.json
```

JSON settings, for a key inside a JSON file the app also writes, such as `~/.claude/settings.json`. Each run sets just that key and leaves the rest of the file alone, so changing a value in the repo reaches machines that already have the file. `key` is a dotted path, or a list when a name has a dot in it. `value` is any JSON value. An optional `notice` is printed at the end of the play, and only when that key changed.

```yaml
json_settings:
  - file: .claude/settings.json
    key: env.ANTHROPIC_DEFAULT_OPUS_MODEL
    value: claude-opus-5-5
    notice: Restart Claude Code to use the new model.
```

Claude model watch, for Claude Code on Vertex AI, where an organization policy decides which models work. When a listed model starts answering through the Vertex project in `~/.claude/settings.json`, the run ends with a notice to move the pins. A model that is already pinned there is skipped. Each other model costs one short request per run, and the check never stops the run.

```yaml
claude_watch_models:
  - claude-opus-5-6
```

GNOME setting. `value` is the text `gsettings get` prints. Booleans are `true` or `false`. A string includes the single quotes that `gsettings` expects, such as `"'prefer-dark'"`. An optional `notice` is printed at the end of the play, and only when that setting changed.

```yaml
gsettings:
  - schema: org.gnome.desktop.peripherals.touchpad
    key: natural-scroll
    value: "false"
```

Public git clone. `dest` is relative to your home directory and follows the directory layout above. Profile files are plain YAML, so write the path out rather than using a template. `fetch: false` clones once and leaves the checkout alone after that. Without it, every run fetches and checks out `version`, which moves you off another branch and fails on local edits.

```yaml
repos:
  - url: https://github.com/hhellbusch/my-ai-workspace.git
    dest: git/public/github.com/hhellbusch/my-ai-workspace
    version: main
    submodules: true
    fetch: false
```

A profile can leave out any key it does not use.

Package and group tasks use `sudo` and install the current version from Fedora, the Cursor yum repo, Microsoft's Visual Studio Code yum repo, Anthropic's Claude Code yum repo, or Google's Cloud CLI yum repo. Each vendor's signing key is imported only after its fingerprint matches the one in `tasks/packages.yml`. A GNOME setting that IT has locked is skipped, with a notice when it differs. The base profile installs Cursor, Visual Studio Code, Vim, git, btop, KeePassXC, Flameshot, jq, yq, and Zoom. The gnome profile turns on night light and eyesight break reminders, and sets the Adwaita wallpaper, Celsius for weather, and the high-contrast palette in Ptyxis. On both GNOME and Cinnamon, Print opens the Flameshot capture. On GNOME that replaces the whole list of custom shortcuts, so a shortcut made by hand in Settings stops working unless it is added to `profiles/gnome.yml`. The cinnamon profile sets the Mint-Y dark orange theme, one panel on top, a flat mouse, and a fast key repeat. Fedora's Vim package makes `vi` run Vim with syntax highlighting, and `EDITOR` is Vim. `~/.vimrc` also highlights code inside fenced markdown blocks. If Cursor or Visual Studio Code is open and its package has an update, the bootstrap stops before installing it. The shell prompt is amuse-hank: user, host, path, git, and time. The git mark needs a font that includes the Powerline glyph. The agents profile installs Claude Code, and the work profile installs Podman. Claude Code follows the stable channel, which trails the latest release by about a week, and updates with the other packages. If an older copy from Anthropic's installer script is still in `~/.local/bin`, the run ends with a notice to remove it, because that copy comes first on PATH. The work profile installs the Google Cloud CLI and reminds you to sign in when it finds no application default credentials. Zoom, pi, and herdr come from their vendors' installers the first time, and starting configs for pi and herdr are copied only when missing. Downloads in `lockfile.yml` follow the upstream channel on every run. The base profile clones Oh My Zsh once; the shell then updates it with `omz update`. It also clones `my-ai-workspace` once, leaves that checkout alone on later runs, and registers it as a Cursor folder. Firefox settings are a blank page for new tabs and windows, strict tracking protection, and KeePassXC instead of the built-in password manager. Add-ons in the lockfile are limited to ones Mozilla recommends or publishes. The bootstrap installs a missing add-on once, and Firefox updates it after that. Firefox can stay open during a run: settings and new add-ons load the next time it starts, and stock bookmarks are removed on a later run while Firefox is closed. Only skeleton bookmarks directly under a top-level folder are removed, and a folder only when everything in it came from the skeleton. Before it changes Cursor, the bootstrap stops if Cursor is open. It waits if Firefox has no profile yet or Cursor has never been opened. A user service is a systemd unit that the bootstrap enables and starts. A unit that a package provides, such as `podman.socket`, needs only its name. A unit kept in this repo goes under `files/home/.config/systemd/user/`; list the unit file under `dotfiles` so it is copied, then name the unit:

```yaml
user_services:
  - workstation-power-profile.service
```

The service restarts when a dotfile with its name in the path changes, such as the unit itself or `~/.local/bin/workstation-power-profile`.

## Running

Install Ansible first, then run the bootstrap. `-K` asks for your sudo password once, for the package and key steps:

```bash
sudo dnf install ansible-core
./bootstrap.sh -K
./bootstrap.sh -K --check
```

Extra arguments are passed through to `ansible-playbook`. `--check` changes nothing outside `~/.cache/workstation`, where it still downloads, so it can report what a real run would change.

## Checks

`./check.sh` runs the checks that need no sudo and no desktop: an Ansible syntax check, ShellCheck on the shell scripts, and the tests in `tests/`. The tests check that each profile uses only known keys and names lockfile entries and dotfiles that exist, and they cover the Firefox bookmark cleanup and the open-app gate. GitHub runs the same script on each push, from `.github/workflows/check.yml`.

The workflow runs in a Fedora container, so the checks use the same Ansible and ShellCheck as the workstation. To run it locally, use `act`, which the work profile installs along with the Podman socket it talks to:

```bash
act push
```

## License

Apache License 2.0. See [LICENSE](LICENSE).
