# Portwright test builds

These workflows test [Portwright](https://github.com/kim-fung/portwright), a tool that helps developers bring Windows apps to Arm64. They build open source apps for Windows on Arm, to see how far the jobs that Portwright writes really get.

**This isn't where you download these apps.** The builds are only tests. They don't come from the apps' authors, who aren't involved. Get each app from its own project.

## How it works

- `make.py` takes the Arm64 job that `portwright suggest --ci` writes for a project, and runs it here without fixing it.
- The Electron apps (ExifCleaner, Amethyst and PI-Desktop) are different. We picked them by hand and wrote their jobs with the project's own commands. Only the change to the project comes from `portwright suggest`.
- ProjectKestrel, project-tauntaun and EyesGuard were new to Portwright. They come from a GitHub search for projects with a Windows build job. Of 60 projects, we took every one with 20 stars or more and a job that can run on its own, and left out three that handle anime downloads or console game files.
- Each app is fixed to one commit. Its source isn't stored here.
- The jobs can only read. Steps that publish something or need secrets are left out, and the first lines of each workflow name them.
- The other apps weren't picked by hand. They are the first ones per language in the [list of our fourth test](https://github.com/kim-fung/portwright/blob/main/docs/validation-4-apps.txt) that need an Arm64 target and get a job that doesn't wait for another job. One was left out, because Windows Defender blocks its download.

Each project keeps its own license. Its build steps in these workflows come from that project.
