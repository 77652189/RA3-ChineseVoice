# 自制战役配音：和关卡线的接口

2026-10-29 和关卡线对齐了分工，语音包在测试台上验证通过（见第 4 节最后一条）。

- 台词来自 RA3-CampaignLab 的策划线流程剧本 `docs/design/flow/<关>.md`，说话人对照 `cast.md`。
- 关卡线编译的是另一份 `docs/story/plans/<关>.md`。A4 会照流程剧本重产这一份，到时每句台词都带说话人，原文照抄流程剧本。
- 先做 A4（ADR 0009）。

## 1. 台词表：每句一个固定编号

- `python -I -X utf8 tools/campaign_lines.py sync [a4 ...]` 读流程剧本里 `简报` 和所有 `台词` 列表，写到 `lines/campaign/<关>.json`。
- 每句有一个编号，如 `A4_007`。剧本改了，编号跟着台词走：
  - 改字、在关里挪位置、前后插删别的句子，编号都不变；
  - 换了说话人算新的一句；
  - 删掉的句子，编号作废，不再分给别的句子。
- 位置按名字记，不按序号：`段「会场」/事件「交还控制」/台词`。
- `status` 列出每关要配几句。只有文本或声线变了的句子才需要重配（配好的记在 `work/campaign/done.json`）。
- **多语言**（总控 2026-10-29）：
  - 每句一个编号，下面挂各语言的文本和音频：`text: {zh: ...}`，音频按语言分开配、分开记、分开交付。
  - 游戏里的事件名各语言相同。英文版以后做成单独的补丁包，用它的音频和字幕盖过中文的。
  - 现在只做中文。流程剧本是中文的，一句的中文改了，它的其他语言文本会被丢掉，等重译。
  - 命令都带 `--lang`，默认 `zh`。
- 单位语音的台词是手写的，不走 `sync`，例如 `lines/campaign/u_ice_engineer.json`。`where` 一栏写的是该句属于哪类单位语音（AudioType）。

## 2. 说话人 → 声线

- `work/voice_design/pilot.json` 里每个角色的 `cast` 就是 cast.md 的键。音色选定记在 `chosen.json`。
- 配音路线：默认用 IndexTTS2；黑尔用 Qwen3 克隆。口音重造以后，路线按试听结果重定。
- `播报`：
  - 和本阵营原版播报一字不差的句子（不算标点），直接用原版那条，不配。表里 `eva` 记的是原版音频名。
  - 其余的播报句子用新造的播报音色，每个阵营一个（用户 2026-10-29 定）。`pilot.json` 里写成 `cast: 播报` 加 `side: 盟军`。
- 外国角色说中文要带本国口音，不能都是中国口音（用户 2026-10-29）。为了让模型学得像，有的角色口音故意写重；为了人设，有的写轻。

## 3. 交付物

- 先配三遍（`dub`），再挑出最好的一遍（`pick`，挑法同原创角色试点），最后生成试听页（`listen`）。命令见 `tools/campaign_lines.py` 开头。
- 配好的音频放在 `work/campaign/<语言>/<关>/CNV_<编号>.wav`，格式是 16 位单声道 PCM。
- 战役台词的"去 AI 腔"润色由策划线负责：它写文风规则，交给 Gemini 润色。配音用润色后的稿子。配音 mod 已有的台词不动（用户 2026-10-29）。
- 同一个文件夹里放一份 `manifest.json`，每句写明：事件名、说话人、原文、时长（秒）、原版播报名（只有播报才有）。
- 游戏里的事件名就是 `CNV_<编号>`，例如 `CNV_A4_007`；字幕用字符串 `DIALOGEVENT:CNV_A4_007`，内容是原文。

## 4. 进 mod、任务脚本怎么播

- 分工（2026-10-29 和关卡线定的）：
  - 配音线写 RA3-CampaignLab 的 `experimental/voice/pack.py`。
  - 关卡线在 plan 和 parts 里接线：挂 `Mission.voice`；脚本检查把 `PLAY_SOUND_EFFECT` 和 `HAS_FINISHED_AUDIO` 的参数限定在 `events` 里；查不到编号就只显示字幕。
- 每句台词是一个 AudioFile 加一个同名 AudioEvent，和原版任务对白的写法一样：
  - SDK 自己把 WAV 编成 XAS；
  - AudioEvent 的参数照原版 `BaseMissionEvaDialogue` 展开写，因为 mod 流不能继承只被引用的原版实例。
- 任务脚本播放照原版：用 `PLAY_SOUND_EFFECT('CNV_A4_007')` 播，下一句等 `HAS_FINISHED_AUDIO('CNV_A4_007')` 再播。
- Pack 照音乐的 Pack 给出这几样：`include`、`files`（编好的音频）、`events`、`strings`（字幕）、`check(files)`。
- 编好的音频不在 splice 出来的流里。所以 `make()` 先在 SDK 构建锁下单独编一次，从那次的输出取音频。
  - 输出放在 `work/sdkb`。路径要短：SDK 的音频编码器超过 260 字符就报错。
- 本机已验证（2026-10-29）：能编出来，编好的音频解码回来和原 WAV 一致（相关度 0.999）。编出来的音频只有 SNS 数据块，SNR 头存在 AudioFile 实例里。
- 原版播报：用 `PLAY_SOUND_AS_IF_IT_WAS_AN_EVA_EVENT` 播。原版音频名和播报事件名不是一回事，对照表还没查。
- **测试台验证过了**（2026-10-29，关卡线的 `build.py voice_bench`，播 `CNV_TEST_001`）：
  1. 音频从 `data\static.12\cdata` 读，放在 `data\static\cdata` 的游戏找不到（那局 4 帧就算"播完"）。所以包里只放 static.12。
  2. 字幕自己出来，显示在屏幕下方的对话框里。
  3. `HAS_FINISHED_AUDIO` 会触发。时长按脚本帧率折算对得上：每秒音频约 44 帧，和原版对白一样。24 kHz 和 48 kHz 两版结果相同，打包时仍统一转 48 kHz，和原版一致。
  4. 没测的：音调和语速（测试台不能出声），要听的话得录音。

## 5. 单位语音

- 照原版的做法：每类单位语音（AudioType）一个 AudioEvent，里面放几条 `<Sound>`，游戏随机挑一条播。
- 事件名用 `CNV_<单位>_Voice<类>`，例如 `CNV_IceEngineer_VoiceSelect`。单位线在 GameObject 的 `UnitSpecificSounds` 里，把 `AudioEntry` 换成这些事件。
- 冰幕工兵：46 句台词已经拟好。还等单位线回答两件事：占领建筑那组、冻冰墙技能那组，各挂在哪个 AudioType 上。

## 6. 已和策划线定的（2026-10-29）

- 播报尽量用原版原话：flowcheck 对照 `lines/eva.csv`，把要新配的列出来。A4 只剩 5 句要新配。
- 真壁不夹英文，改成"爱用洋气的外来词"（派对、秀、拜拜这类音译词）。
- A4 流程稿用户初看已过。S1、J7 还要改，先不配。
