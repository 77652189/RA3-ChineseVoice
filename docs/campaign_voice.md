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
- **多语言**：每句一个编号，下面挂各语言的文本（`text: {zh, en, ru, ja}`），音频按语言分开配、分开记、分开交付，游戏里的事件名各语言相同。字幕语言和配音语言是两回事，国际版的做法见第 7 节。命令都带 `--lang`，默认 `zh`。
- 单位语音的台词是手写的，不走 `sync`，例如 `lines/campaign/u_ice_engineer.json`。`where` 一栏写的是该句属于哪类单位语音（AudioType）。

## 2. 说话人 → 声线

> 2026-11-01（ADR 0013）：下面"外国角色说中文要带口音"和中文版全配中文的做法作废，见第 7 节。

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

## 7. 多语言：剧情对话配一套原声，播报、情报官、新单位语音本地化（ADR 0013，2026-11-01 用户定）

权威是关卡线仓库的 `docs/adr/0013-voice-language-by-role.md`；这一节是配音线的落地。第 1～6 节里"所有角色说中文、带口音"的做法作废。

| 声音 | 中文版（中文字幕） | 国际版（英文字幕） |
| --- | --- | --- |
| 剧情角色的对话 | 阵营母语原声：盟军、未来科技 en，苏联 ru，帝国 ja | 同一套原声 |
| 战场播报 | zh | 玩家阵营的母语（A4 是 en） |
| 情报官（沃斯、卡佳、千岁，cast.md 身份列） | zh | 阵营母语 |
| 新单位语音（冰幕工兵） | zh | 阵营母语（玩家阵营的语言） |
| 原版单位语音 | 配音 mod 现成的中文 | 原版英语 |

两个版本用同一套事件名（`CNV_A4_007`），关卡逻辑、`HAS_FINISHED_AUDIO` 不变，只换字幕和哪一条音频。

### 7.1 文本：每句挂各语言的文本

- `lines/campaign/<关>.json` 里每句 `text: {zh, en, ru, ja}`：
  - `zh` 是流程剧本的原文，**是唯一来源**，其他语言都从它译；
  - `en` 每句都要有，因为国际版字幕全部用英文，包括说俄语、日语的角色；
  - `ru`、`ja` 只有说该语言的角色才需要；
  - 单位语音组（`group`）不要字幕，只要说话用的那种语言的文本。
- **说出来的文本** = `text[配音语言]`；**字幕** = `text[字幕语言]`。说英语的角色这两者是同一句。
- 译文要照术语表和 cast.md 的说话习惯译，口癖按目标语言重写（不是逐字翻）。多音字表（`dub.tts_text`）只管中文，其他语言不用。

### 7.2 一句要配哪几种语言

- **母语**（`voice_lang(t, o)`），按这个顺序取第一个有的：
  1. 这一句自带的 `voice_lang`（特殊情况手写）；
  2. 说话人的阵营（cast.md「阵营」列）：盟军、未来科技→`en`，苏联→`ru`，帝国→`ja`；
  3. 播报、新单位语音（没有阵营）：这一关表头 `side`（玩家阵营）对应的语言。
- **本地化的句子**（`localized(t, o)`：播报、情报官——cast.md 身份列是「情报官」的角色、新单位的语音组）要配两种：`zh` 和母语。其余剧情角色的对话**只配母语**。
- 对照关系写在 `tools/campaign_lines.py` 的 `FACTION_LANG`，cast.md 改了阵营或身份就跟着变。
- **每个版本用哪条音频**：`campaign_lines.py route <关> --version zh|intl` 逐句列出事件、音频语言、文件路径、字幕语言和字幕（json）。中文版：本地化的句子用 zh，其余用母语；国际版：全用母语。
- 中文版里，剧情角色的句子还没有母语录音、但有 ADR 0013 之前配的 zh 录音时，`route` 暂时指到 zh 那条（`interim: true`，A4 试玩用），母语录音一交付就自动换过去，不用返工。

### 7.3 音频放哪、怎么交

- `work/campaign/<语言>/<关>/CNV_<编号>.wav` 加同目录的 `manifest.json`；格式同中文：16 位单声道 PCM（打包时统一转 48 kHz），manifest 每项 `event`、`who`、`text`、`seconds`，再加 `voice_lang`。
- **每个语言目录只放该语言配过的句子**。例：A4 的 `zh/A4/` 只有沃斯和播报新句子，`en/A4/` 有所有 en 句子（司令、沃斯、科尔、播报）。
- `manifest.json` 的 `text` 是**说出来的文本**；字幕不在 manifest 里，构建读 `lines/campaign/<关>.json` 的 `text.<字幕语言>`（中文版 zh，国际版 en）。
- **一关的完整事件清单是台词表 `lines/campaign/<关>.json`**（不再是 zh 目录的 manifest），每个版本逐句的音频用 `route` 查。缺了的在构建时列出来，不静默；冰幕工兵的英文组没交之前保留原版语音。
- 原版播报（`eva` 那一类）还是播原版那条，两个版本都一样，不配。

### 7.4 中文改了以后，旧译文怎么办

- `sync` 发现一句的 `zh` 变了，**这句的 en、ru、ja 文本一起丢掉**（它们是照旧中文译的），`status --lang en` 会列成"未译"，等重译。旧译文不保留在表里，要看用 git 历史。
- 音频记录按 `语言 + 文本 + 声线` 比对（`work/campaign/done.json`）：文本和声线都没变的句子不重配；文本变了的要重配，旧 wav 在重配交付之前还在原位，重配后被覆盖。
- 删掉的句子编号照样作废，各语言一样。

### 7.5 声线

- 每种配音语言**单独**挑参考音，不共用：`zh` 用 `chosen.json`；其他语言放 `work/voice_design/<语言>/<角色>/ref_<k>.wav`，选定记在 `chosen_<语言>.json`。同一个角色在不同语言里可以是同一个人设，音色不必相同，在试听页上让用户挑。
- 参考音继续用 VoiceDesign 按文字描述造（用户 2026-11-01 听过真人语料，否决了，见 `docs/voice_corpus_survey.md`）。英语的描述 `pilot.json` 里本来就有英文版。
- 配音路线：IndexTTS2、Qwen3 对英语可用；俄语、日语只有 Qwen3（IndexTTS2 不支持），试配页已出，路线等用户听了再定。每种语言挑音色和路线用 `tools/voice_lang.py`（`design` / `trial` / `page` / `choose`）。

### 7.6 命令

`status`、`dub`、`pick`、`listen` 都带 `--lang`，默认 `zh`。`dub --lang en` 要这句有 `text.en` 和该语言的声线才会配；没有的跳过并在 `status` 里列出。

### 7.7 现状

- `zh` 配的是本地化句子（A4 沃斯 46 句已配；播报新句子；冰幕工兵 46 句待配）；剧情角色（司令、科尔……）的对话改成只配母语，不再配 zh。
- A4（69 句）和冰幕工兵（46 句）的 `text.en` 已译；用户已挑英语音色（`chosen_en.json`），A4 en 65 句、冰幕工兵 en 46 句已配并用 Whisper 核对（11-01）。ru、ja：Qwen3 VoiceDesign 造了候选音色并做了试配页；Qwen3 支持俄日语，IndexTTS2 不支持。
- 外语配完先用 Whisper 转回文字核对（`pick --lang` 已按语言做这一步，CER 超标的句子要重配）；国际版发布前请会俄语、日语的人抽听。

## 8. 响度：所有交付的台词统一到同一个目标（2026-11-03）

- **起因**：用户试玩 A4 中文版："男声播报的地方声音很小"。实测（`tools/loudness.py report`）：A4 配音交付时 −18.5～−25 LUFS，男声司令 −23.9、科尔 −25.1，沃斯（女声）−18.5（中）/ −21.3（英），播报 −17～−19；原版对白实测（`tools/loudness.py ref`，`work/campaign/loudness_ref.json`）：EVA −12.3、盟军情报官 −12.6、单位语音 −12.4、指挥官 −14.6、任务对白各角色 −12～−18，峰值全部贴 0 dBFS（原版是限幅过的，峰值响度比约 12 dB；TTS 的句子约 20 dB）。
- **目标**：**−14 LUFS（整句积分响度），真峰值 ≤ −1 dBTP**。依据：原版对白中位在 −12.3（EVA、情报官）到 −14.6（指挥官）之间，取靠指挥官一侧，免得比原版的播报更响。数值在 `tools/loudness.py` 的 `TARGET_LUFS`，改一处全管线跟着变。
- **做法**：`loudness.normalize`：峰值太高的句子（峰值比响度高 14 dB 以上）先轻压缩（比自身响度高 2 dB 以上的部分按 4:1 压），再统一增益到目标，最后前瞻限幅（3 ms 前瞻，80 ms 释放），不够再微调增益。不改音高、不改时长。限幅压力：男声句子增益 +11～+16 dB，峰值处最多压 10～13 dB，约 25～35% 的采样被压 3 dB 以上——这就是"拉到原版响度"必须付的代价（原版也一样），试听页 `work/campaign/loudness_ab/index.html` 有处理前后对比，耳朵有意见就把目标降到 −16。
- **固定步骤**：`campaign_lines.py pick` 把选中的录音复制成交付文件后立刻 `loudness.normalize_file`，以后新配的句子自动统一；对已交付的文件跑 `python -X utf8 tools/loudness.py fix --lang zh|en [--level A4]`（幂等，已经在目标 ±0.5 LU 内的不动）。`takes/` 里的原始录音不动，要重来随时重新 `pick`。2026-11-03 对 A4（zh 57 句、en 73 句）和冰幕工兵（zh、en 各 46 句）跑过，处理前的备份在 `work/campaign/_prefix_loudness/`。
- 测试 `tests/test_loudness.py`。系统审计见 `tools/audit_campaign.py`（结构性问题）、`tools/audit_voices.py`（角色音色一致性）。

