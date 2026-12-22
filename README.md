# Screenshot Animation

[简体中文](README_CN.md) · [Skill](skills/screenshot-animation/SKILL.md) · [MIT](LICENSE)

Turn a screenshot into a looping MP4 with any AI agent that can view images, edit files and run local commands. A star can bounce between chat bubbles or hitch a ride on a spinning record. Your agent plans the action from the screenshot. A local Python renderer animates the layers, moves the camera and adds sound effects in sync with each bounce.

![A star springs across a chat and a music player](examples/preview.gif)

| Original demo | Video with sound | Source | Editable scene |
| --- | --- | --- | --- |
| Wish · chat | [15 s · 1080 × 1440 · 60 fps](examples/chat.mp4) | [PNG](examples/chat.png) | [JSON](examples/chat.json) |
| Afterglow · music player | [6 s · 540 × 720 · 30 fps](examples/player.mp4) | [PNG](examples/player.png) | [JSON](examples/player.json) |

## Use with your AI agent

Set up the [local dependencies](#run-a-demo-locally), then choose the setup that fits your agent.

- **Agents with skill support** — Copy the entire [`screenshot-animation` folder](skills/screenshot-animation) into your project’s skills directory. Examples include `.claude/skills/` for Claude Code, `.gemini/skills/` for Gemini CLI and `.github/skills/` for GitHub Copilot.
- **Other agents** — Open this repository in your agent’s workspace and ask it to read [`skills/screenshot-animation/SKILL.md`](skills/screenshot-animation/SKILL.md) and follow the instructions.

<details>
<summary>Install with the Codex skill installer</summary>

Send this command to Codex, then restart Codex.

```text
$skill-installer install https://github.com/jxljxlxyq/screenshot-animation/tree/main/skills/screenshot-animation
```

</details>

Attach a screenshot and try this prompt.

> Use the screenshot-animation skill to make a 15-second loop. Pick a detail from this screenshot, let it interact with two nearby elements and spring back into place. Follow it with the camera. Add synchronized sounds and deliver an MP4.

The default is a 3:4 H.264 MP4 at 1080 × 1440, 60 fps, with 48 kHz stereo audio. Specify another aspect ratio or duration in your prompt. Interactions take place in the video. The skill does not click real buttons or send messages.

## Run a demo locally

Use Python 3.10+ and put FFmpeg with libx264 and AAC, plus ffprobe, on your PATH. From the repository root in a virtual environment, run the commands below.

```sh
python -m pip install -r requirements.txt
python skills/screenshot-animation/scripts/animate.py inspect examples/player.png work/map
python skills/screenshot-animation/scripts/animate.py preview examples/player.json work/proof
python skills/screenshot-animation/scripts/animate.py render examples/player.json work/loop.mp4
python skills/screenshot-animation/scripts/animate.py verify examples/player.json work/loop.mp4
```

Open the contact sheets in `work/proof` to check framing. Rendering also runs verification. Choose a fresh output filename on each run.

For a new image, your agent or a human editor chooses the subject, masks, timing and contacts. The CLI needs a matching scene JSON. The inspector suggests regions, and the renderer works offline once dependencies are installed. Scene paths are relative to the JSON file.

Read the [scene format](skills/screenshot-animation/references/scene.md) and [motion guide](skills/screenshot-animation/references/directing.md) in Chinese. Both demos use fictional interfaces. Remove private details from your screenshots before sharing them.
