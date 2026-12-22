# 截图互动动画

[English](README.md) · [技能说明](skills/screenshot-animation/SKILL.md) · [MIT 许可证](LICENSE)

把一张截图变成带音效的循环动画。任何能看图、读写文件并执行本地命令的 AI Agent 都可以使用这个技能。星星可以踩着聊天气泡弹跳，也可以跳上播放器里的唱片，跟着转一圈。Agent 根据截图设计分镜，本地 Python 引擎负责图层动画、镜头跟随和音效合成。

![星星在聊天界面和音乐播放器中穿行](examples/preview.gif)

| 原创示例 | 带音效的成片 | 原图 | 可编辑场景 |
| --- | --- | --- | --- |
| 许愿 · 聊天界面 | [15 秒 · 1080 × 1440 · 60 帧每秒](examples/chat.mp4) | [PNG](examples/chat.png) | [JSON](examples/chat.json) |
| 落日余温 · 音乐播放器 | [6 秒 · 540 × 720 · 30 帧每秒](examples/player.mp4) | [PNG](examples/player.png) | [JSON](examples/player.json) |

## 在不同的 AI Agent 中使用

先按[本地示例](#在本地复现示例)准备运行环境，再选择适合你的使用方式。

- **支持技能的 Agent**　将整个 [`screenshot-animation` 文件夹](skills/screenshot-animation)复制到项目的技能目录。Claude Code 可用 `.claude/skills/`，Gemini CLI 可用 `.gemini/skills/`，GitHub Copilot 可用 `.github/skills/`。
- **其他 Agent**　在 Agent 的工作区打开本仓库，让它阅读 [`skills/screenshot-animation/SKILL.md`](skills/screenshot-animation/SKILL.md) 并按说明执行。

<details>
<summary>使用 Codex 技能安装器</summary>

将下面这行发给 Codex，安装后重启 Codex。

```text
$skill-installer install https://github.com/jxljxlxyq/screenshot-animation/tree/main/skills/screenshot-animation
```

</details>

附上截图，试试这句话。

> 用 screenshot-animation 技能把这张截图做成 15 秒循环动画。挑一个有趣的小元素，让它跳出来，和周围两个元素互动，再弹回原位。镜头跟着它走，按动作配音效，直接交付 MP4。

默认输出 3:4、1080 × 1440、60 fps 的 H.264 MP4，带 48 kHz 立体声。可以在提示里指定其他比例和时长。所有互动都在视频里完成，不会操作真实应用或发送消息。

## 在本地复现示例

准备 Python 3.10 或更高版本。将支持 libx264 和 AAC 的 FFmpeg 以及 ffprobe 加入 PATH。在仓库根目录激活虚拟环境后执行以下命令。

```sh
python -m pip install -r requirements.txt
python skills/screenshot-animation/scripts/animate.py inspect examples/player.png work/map
python skills/screenshot-animation/scripts/animate.py preview examples/player.json work/proof
python skills/screenshot-animation/scripts/animate.py render examples/player.json work/loop.mp4
python skills/screenshot-animation/scripts/animate.py verify examples/player.json work/loop.mp4
```

在 `work/map` 查看坐标网格和候选框，在 `work/proof` 检查底图和抽帧。渲染完成后会自动验收，重复渲染时请换一个输出文件名。

换图时，需要由 Agent 或人工根据新图编排主角、蒙版、接触点和节奏。命令行渲染器读取对应的场景 JSON，素材路径相对于 JSON 所在目录。依赖安装后，渲染器可以离线运行。

详细参数见[场景格式](skills/screenshot-animation/references/scene.md)和[动作设计](skills/screenshot-animation/references/directing.md)。两个示例都使用虚构界面。分享自己的作品前，记得检查截图里的私人信息。
