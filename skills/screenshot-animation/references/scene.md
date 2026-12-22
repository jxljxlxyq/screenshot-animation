# 制作与场景参数

以下命令的 `<runner>` 指本技能目录内的 `scripts/animate.py` 完整路径。路径含空格时加引号。用同一个 Python 环境运行。需要 Python 3.10+、Pillow、NumPy、SciPy、OpenCV 以及 PATH 中的 FFmpeg（libx264、AAC）和 ffprobe。仅在缺少模块时于任务工作目录建立虚拟环境并用该环境的 python -m pip install pillow numpy scipy opencv-python-headless 安装。先检查本机已有工具。素材与中间文件留在当前任务的工作区。

```text
python -B "<runner>" inspect work/input.png work/map
python -B "<runner>" preview work/scene.json work/proof
python -B "<runner>" render work/scene.json outputs/animation.mp4
python -B "<runner>" verify work/scene.json outputs/animation.mp4
```

inspect 产生 grid.png、regions.png、regions.json。以源截图像素计量，原点在左上，x 向右，y 向下。先看原图再核对候选框。小字、渐变图标、深色界面或相邻按钮容易漏检或误合并，必要时自行测量。preview 产生 clean.png 与 sheet-*.jpg。clean 是同时去掉所有图层的测试底图。成片只会在某一层运动时移走它原来的像素。render 会自动执行 verify，已有同名文件时另取文件名。

## 场景格式

UTF-8 JSON。以下展示一枚圆点跳到按钮上再归位的短例子。坐标假定原图为 720 × 960，必须根据实际截图重写。时刻为秒。正式成片按用户时长编排，默认 15 秒。

```json
{
  "source": "input.png", "duration": 3, "fps": 60, "size": [1080,1440],
  "hero": "dot", "matte": "#eeeeee",
  "layers": [
    {"id":"button","box":[380,640,180,60],"mask":"key","pivot":[0.5,1]},
    {"id":"dot","box":[90,180,40,40],"mask":"ellipse","shadow":5,"trail":true,
     "track":[
       {"t":0.3},
       {"t":0.5,"to":[104,212],"scale":0.88,"angle":-12},
       {"t":1.3,"to":[470,609],"arc":180,"ease":"linear","scale":1.55,"angle":360},
       {"t":1.39,"to":[470,623],"scale":1.55,"angle":360},
       {"t":2.55,"to":"home","via":[105,88],"angle":720}
     ]}
  ],
  "events":[
    {"t":0.5,"id":"dot","sound":"zip","hz":330,"squash":-0.18},
    {"t":1.3,"id":"dot","target":"button","react":"press","sound":"spring","hz":660,"burst":"#FC9841","shake":0.6},
    {"t":2.55,"id":"dot","sound":"bell","hz":990,"squash":0}
  ],
  "camera":[[0.2,360,480,1],[1.27,448,580,1.58],[2.65,360,480,1]],
  "review":[0.48,1.15,1.85]
}
```

### 元素和运动

- source 是相对场景文件的路径或绝对路径。size 必须是偶数宽高，duration × fps 应为整数。默认铺满可容纳整图的最大面积，余边用 matte 的 #RRGGBB 色填充。长截图可先选有效区域，或通过镜头分区跟拍。禁止强行拉伸纵横比。mute 为 true 时不添加声音。
- layers 按从后向前的顺序绘制活动图层。id 唯一，hero 引用其中之一。box 为 [左,顶,宽,高]。在四周留少量背景。避免两个独立图层共享前景像素，嵌套元素要拆分成干净底层和独立前景。静止元素保持在底图，若需要遮挡主角可在工作副本中追加前景绘制。
- mask 默认为 rect，适合整块卡片。ellipse 适合圆形头像。key 与边缘中位色或指定 key 色比较，保留色差大于 threshold（默认 7）的部分，适合纯底小图标。复杂轮廓可把 mask 设为原图坐标的多边形点数组，或使用 "mask":"file","file":"mask.png" 指定与框同尺寸的灰度蒙版，白色保留，黑色透明。fill 默认为 auto，以框边缘中位色修补原位。可设 #RRGGBB 或 inpaint。避免在复杂人脸、图表、文字上猜补细节，优先使用自然边界或重绘已知几何结构。当徽章内部的白色勾和外围底色一致时，可加 "solid":true 保留封闭轮廓内的原像素。唱片或圆形按钮有多条反光边时，按外形手选完整内盘，勿直接采用某一条反光的候选框。shadow 为阴影半径（源像素），trail 为布尔值，comet 可设 #RRGGBB 绘制渐细速度线，pivot 为归一化旋转缩放中心，默认 [0.5,0.5]。
- track 按严格递增的正时间 t 编排，每项描述抵达的姿态。起点自动为原位、原大小、0 度。每项省略 to、scale、angle 时分别取原位、1、0，停留要重复相同姿态。to 为中心坐标或 home。角度沿顺时针累积，转一圈后维持 360 可防倒转。结束时须归位、恢复原尺寸和完整圈数。仅作为道具接受反馈的层可不写 track。
- 每段可设 arc（中点向上抬升量，可负）、via（二次贝塞尔控制点）、ease（smooth、linear、in、out、snap）。抛物线用 linear 保留落地速度，配合短促压缩。camera 的每项为 [秒,焦点x,焦点y,相对整图的倍率]，由 PCHIP 插值。0 和片尾自动插入全景，两端不要重复写相同时刻。默认限制平移避免露边，clamp 设为 false 可在留白区活动。
- events 中 id 指触发者，t 是动作与声音共用的接触时刻。squash 默认为 0.35，负数为纵向拉长，纯声音设 0。target 选填，指定另一层的 id。react 可为 press、swing、pluck、spin、pulse，power 调节强度，默认 1。shake 约 0.2–1，burst 为粒子颜色，at 可指定粒子中心坐标或图层 id，radius 控制散射范围。片尾为反应预留约 1 秒，最后的铃音可用 squash 为 0 的纯声音事件。
- sound 可用 tap、bell、spring、pop、air、thud、zip、tick、none。hz 控制音高，gain 控制相对音量，length 控制秒数，pan 从 -1 到 1，默认随声源，sweep 可设 ±1 增加左右移动。用多个事件叠加时只给一个设置形变。默认有声模式至少需要一个有效音效。
- 可选 cords 数组，例如 [{"start":6,"end":7.6,"points":[[96,300],"dot",[96,660]],"color":"#FFA532","width":5}]。端点与中间点均可绑定元素或坐标。review 是额外抽检的秒数数组。

### 定制与修正

复杂道具形变、路径遮挡、整排文字波动等可在当前任务复制 scripts 后修改 motion.py 的 Scene.frame。point 将源坐标转成输出坐标，z 是像素倍率，OpenCV 颜色顺序为 BGR。新增几何动作时注意按 z 缩放描边，使用场景时钟驱动，保留 preview、render、verify 的相同逻辑。文字波动也可将相关字拆成小框，逐个错开约 0.03–0.08 秒触发 press。旋转字体和小头像要检查是否因放大失真，尽量选择高清源或减少推近倍率。适合直接重绘的矢量元素可按需用其他渲染器，沿用同一验收流程。
