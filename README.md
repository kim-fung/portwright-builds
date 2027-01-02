# Portwright test builds (archived)

**This repository is archived. No new tests run here.**

It was used in December 2026 and January 2027 for two things:

- **Testing [Portwright](https://github.com/kim-fung/portwright),** a tool that helps developers bring Windows apps to Arm64. The workflows build open source apps to see how far the jobs that Portwright writes really get.
- **Testing changes before they were proposed to other projects,** mostly Windows Arm64 builds and a few bug fixes. An AI assistant wrote most of these workflows and scripts. The scripts installed, started and used the apps, not a person.

**This isn't where you download these apps.** The builds were unofficial tests, not releases. Get each app from its own project.

**Some files and logs were removed when this repository was archived:** the built apps, because they aren't ours to offer for download, and the logs of 31 runs, because they showed temporary signing keys. Those keys were made only for the tests. GitHub deletes the remaining files and logs by itself, after 90 days or sooner.

## How the first tests worked

- `make.py` takes the Arm64 job that `portwright suggest --ci` writes for a project, and runs it here without fixing it.
- The Electron apps (ExifCleaner, Amethyst and PI-Desktop) are different. We picked them by hand and wrote their jobs with the project's own commands. Only the change to the project comes from `portwright suggest`.
- ProjectKestrel, project-tauntaun and EyesGuard were new to Portwright. They come from a GitHub search for projects with a Windows build job. Of 60 projects, we took every one with 20 stars or more and a job that can run on its own, and left out three that handle anime downloads or console game files.
- Each app is fixed to one commit. Its source isn't stored here. Most workflows name the commit or version, and `patches` has the changes that were tested.
- The jobs can only read. Steps that publish something or need secrets are left out, and the first lines of each workflow name them.
- The other apps in the first tests of Portwright weren't picked by hand. They are the first ones per language in the [list of our fourth test](https://github.com/kim-fung/portwright/blob/main/docs/validation-4-apps.txt) that need an Arm64 target and get a job that doesn't wait for another job. One was left out, because Windows Defender blocks its download.

Each project keeps its own license. Its build steps in these workflows come from that project.
