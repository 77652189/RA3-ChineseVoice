# 交接：配音线

状态与路线以 `docs/phase2_scope.md` 为准。

## v1.2.2（12-14，在线更新）
- 波能坦克 `IUWaveF_VoiSelUndb` 原文 They rebel!，当初听写成 David Bell 留空没配，游戏里播英文；补译「他们造反了！」（同海啸坦克 IUTsuna_VoiSelUnda），10 条候选用户选 A（_7）。补丁 `patches/20261214-2303`（与 v1.2.1 比只有两游戏 empire 包和起义带 e 的 core 变了，解包核对只多这一句）= GitHub Release v1.2.2（latest，92 个附件，线上 manifest 与本地一致、ra3 empire 包 sha256 一致）。没进游戏实测。
- 全部单位/EVA/指挥官里"听写乱码留空"的还有 12 句：10 句是武士、海啸、鬼王的吼叫（该留原声），新堀 JUShino_VoiSelWatc 像喘气，百合子 JUYurik_VoiAttSpef（听写 Who said who?）原文不明，有人报再查。

## v1.2.1（12-11，只发在线更新，不出完整包；用户定）
- B 站评论区报的苏联战斗工程师 4 句：SelUnde 原文是 good lung（译「那可是我那片好肺啊！」）、MovCapc 原文是 For guy like me（「我这号人？小菜一碟。」）、MovWatb「我忘带肥皂了」开头一顿一顿像狗叫（原版是拖长的 I forgo-o-ot，模型模仿成断续短音；补了 emo_alpha 0.3 的 5 条，开头变成连续拖长音）、MovEf 改「行吧……行吧……」（emo_alpha 0.9）。用户在 `work/choose/` 四句都选 A。旧录音和旧候选在 `archive/comment_redub_20261211/`，配音命令 `work/logs/comment_redub_1211.sh`。「中弹」那条没改：10-16 已按 弹→蛋 重配过、打分读 dan，评论者可能是旧版。
- 补丁 `patches/20261211-2312`（`--base 20261017-0012 20261013-1101 --version 1.2.1`）：与 v1.2 比只有两游戏的 soviet 补丁包和起义时刻带 s 的 core 变了；解包核对两游戏都只有这 4 句不同、解码与 voices/ 一致。1.2 玩家下载：原版约 35 MB（独立数据流整个苏联包换新），起义约 1.5 MB。
- `cmd_patch` 的删除检查放行独立数据流里改名的 cdata（实例哈希随内容变，旧名只在旧补丁里，安装器会先清旧补丁）。`choose_takes.py` 支持单位批次（参考音默认 original/<批次>）。
- 已发：GitHub Release v1.2.1（latest，92 个附件，线上 manifest 与本地一致、ra3 soviet 包 sha256 一致）。没进游戏实测（打包路径与 v1.2 相同，只换了 4 句）。下一个补丁照样 `--base 20261017-0012 20261013-1101`。

## 当前切片：兼容日冕等大型 MOD（12-07 总控转达用户决定，v1.2 已发）

- **原因**（10-15 的观察 + 12-07 测试台模拟）：日冕用 `-modConfig` 带进自己的 EVA 音频（和长度表），mod 配置里的包排在基础配置前面，同路径文件先到先得，所以我们放在原版路径的 cdata + core 被盖掉；不是没加载（10-15 单位语音、过场都是中文，只有 EVA 是日冕的）。
- **做法**（学 Abgetrennter/RA3-VoicePacker 的思路，代码自己写）：原版红警3每个语音组件改成独立数据流 `data\additionalmaps\mapmetadata_cnvoice_<组件>.*`（`ra3voice/slotfree.py`，`ra3cv.SLOTFREE_GAMES = {'ra3'}`）：AudioFile 沿用原版类型和实例 id、换成自己的实例哈希和长度，引用区为空，不带 mod.* / mod.str。游戏会打开所有已加载包里的 `data\additionalmaps\mapmetadata_*.manifest`（原版 MapsExtra.big 的 mapmetadata_ra3bonus 也是这样），所以装在基础配置里就行，**不改日冕的 skudef**（日冕启动器每次启动都会重写它）。红警3不再要 core；起义时刻不变。
- **测试台模拟（12-07，1.12 + -modConfig，按钮点击音换成测试音，系统回放录音找频率）**：只装新数据流 → 听到我们的音；模拟 mod（自带 audio.bin + 原版路径 cdata，即日冕的做法）→ 听到 mod 的音；模拟 mod + 新数据流 → 听到我们的音、mod 的音没出现；mod 用 mod.* 清单覆盖 AudioFile 本身就不生效。探针脚本在 scratchpad（`build_probe.py`、`run_probe.py`），没进仓库。
- **对局内（12-07 晚，测试台 2 号位，按 nav.json 进盟军第一关）**：只装新数据流 → 任务简报 / 载入阶段的串流情报对白（49.7 s 起 3.4 s）和进对局后（74.7 s）都是我们的音；模拟日冕 + 新数据流 → 同一时刻是我们的音，mod 的音没出现；只装模拟日冕 → 同一时刻是 mod 的音（而且被截短，说明 mod 带进的长度表不配套就会截断）。后两轮都在载入中途崩（0xC0000005 / 666），只装模拟 mod 也崩，是模拟 mod 本身的问题（只有 audio.bin + cdata 的假 mod），不是新数据流。探针脚本拷在 `work/qa/corona_probe/`（不进 git）：`run_probe.py <case> [--ours --big cnvmis] [--mod FakeMis] --nav`，`segs.py <case>` 找测试音。
- **真日冕实测通过（12-07 晚，日冕 3.259，启动器 3.12.9711.1）**：专用测试副本 `work/cnvbench/RA3`（make_bench.ps1 建，`work/qa/corona_probe/prep_cnvbench.py` 把 .game 换成真拷贝、换上 dist/ra3 的六个新包、去掉 core），用 `corona_gamepath.py bench|restore` 临时把启动器的 GamePath 指过去（用户原设置已还原）。日冕的 .lyi 是加密的，只能由它的启动器注入后启动，所以由用户点启动、打一局遭遇战：**EVA 中文、单位语音正常、日冕正常**。`watch_corona.py` 拿了测试台锁、记下日冕生成的配置（add-config 测试副本的 RA3_chinese_t_1.12 + set-search-path mods\corona），Steam 目录只多了别的会话跑原版 1.13 写的两个日志。用户看到的两次"原版加载界面、几秒后出问题"是 Steam 目录的原版 1.13（C&C Online / Tacitus，20:03 ntdll 崩溃），不是日冕、也不是测试副本，日冕启动器日志里只有一次被拒（游戏已在运行）和一次成功启动。
- **已发 v1.2（12-07/08）**：补丁 `patches/20261207-2014`（基底 20261017-0012 与 20261013-1101；红警3 没有 core，旧玩家的 core 留着无害）= GitHub Release v1.2（92 个附件，latest，线上 manifest 与本地一致、抽查 sha256 一致）；完整包 `release/红警3中文配音MOD_v1.2_{完整版,原版,起义时刻}.zip`（用户自己换网盘）；高帧率插件换成 1.9.7-cnvoice，SAGE-smooth smooth-on-fix 已推到公开 fork（FPS_SOURCE = c2b3da2d7e546a7cea15fec40fc6de27a4787200）；README 加了致谢（RA3-VoicePacker 思路、SAGE-Unlocked、IndexTTS2）；B 站动态 https://t.bilibili.com/1279327266961096725 ，视频置顶评论（320645749168）下回复 rpid 326398635584（用户定：其他评论不逐条回）。帝国武士 P6 也随这次发了。更新说明草稿 `release/v1.2_更新说明草稿.md`、B 站草稿 `release/v1.2_B站动态草稿.txt`。下载量：已在线更新到 1.1.4 的原版约 540 MB（安装器复用 1.1.4 已下的过场补丁），更早的约 1.3 GB。新安装器已在 `work/cnvbench` 上静默装过一次（没有 core、六个组件在 EnglishAudio 前），启动到主菜单正常；自动导航在那份副本上没进战役（菜单默认展开在“对决”），对局内由用户的日冕实测覆盖。

## 当前切片（最新）：AI 那期视频整集旁白（2026-12-11 总控转用户决定）
- **定了**：旁白声线 = GPT-SoVITS **v2ProPlus + 中文超级要塞参考**（试听页最右列，用户："这个质量可以作为成品了"）。**IndexTTS2 断句修复暂停**（不稳定、生成慢，下面那节只留作记录）。
- **做法**：`tools/narr_episode.py`（gen / pick / page；稿子 RA3-CampaignLab `work/re/video/ai_episode_voiceover.md`，只取 `>` 旁白行，`【】` 行收一个镜头：镜头号 = 前面收过的 `【】` 数 + 1）。逐句 5 遍，Whisper（拼音字错率）+ 多余停顿 + UTMOS 自动挑，不合格的遍（字错率 >25%、时长离群）淘汰；成品 `work/narr/ai_episode/final/S<镜头>_<行>_<句>.wav` 和拼好的 `S<镜头>.wav`，`manifest.json` 带每遍分数，`review.html` 只列可疑句。外文专名/数字的念法在脚本 `NAMES`（AlphaStar→阿尔法斯塔、DeepMind→深度思维、Shinzo→新佐、Giles→吉尔斯，后者是项目术语），数字逐位念成中文；字幕仍用稿子原文。
- **做完（12-11）**：稿子中途被总控压成第二版（43 句、镜头号用稿里的 #N），第一版 89 句的音频作废（留在 `takes_v1/`）。第二版 43 句 × 5 遍全部合格（字错率 ≤7%，没有胡言乱语/空音），成品 `work/narr/ai_episode/final/`：逐句 `S<镜头>_<行>_<句>.wav`（32 kHz 单声道）和每镜头拼好的 `S02.wav`…`S13.wav`、`S07a/S07b.wav`；`manifest.json` 带每遍分数；**待听页 `work/narr/ai_episode/review.html` 只列 4 句**：S03_02_02、S12_04_01（句中多一处停顿）、S07b_01_01（自然度分 2.39 偏低）、S12_01_01（阿尔法斯塔的念法）。专名念法在 `NAMES`，改了要对相关句重跑 gen（删对应 takes）+ pick。稿子再改就重跑 `gen`（按句编号续跑，**稿子改字后旧编号的遍会错配，先把 takes/ 里受影响的删掉**）。

### 前一节：GPT-SoVITS 电音 + IndexTTS2 断句（已做完，用户已听）
**电音（试听页 `work/qa/electric/index.html`）**
- 6 kHz 占比和手写的谱指标（高频周期性、音高抖动、LTAS 峰度）都分不开 GSV 和真人，已放弃（旧脚本在 `work/qa/electric/old_tools/`，不进仓库）。**能用的旁证是 UTMOS**（`tools/electric_mos.py`，tarepan/SpeechMOS 的 utmos22_strong，权重缓存 `work/qa/electric/hub`，不进 git）：游戏单位语音本身只有 1.8 左右（带处理），所以只比同条件对照。
- 控制变量（`tools/gsv_electric.py`，8 句电影台词 + 4 句旁白，每句 2 遍，干净英文真人参考 UTMOS 3.36、超级要塞原声 2.44）：v5dev 现用 2.16 / 2.30（电影/旁白）；v5dev 引导强度 cfg_rate 0 → 1.26、0.6 → 1.5（会崩）、1.8 → 2.16、2.5 → 2.19 / 1.94（没改善）；采样步数 64 → 2.14（没改善）；**v2ProPlus 2.85 / 3.35，中文参考 3.08**。所以电音的主因在 v5dev 这个模型本身（不是参考带的机械效果：干净人声参考照样低；也不是 fp16 / 步数 / 引导强度），换 v2ProPlus 同样参考下明显更干净。**代价**：v2ProPlus 在电影句上有几遍胡言乱语（10-21 重跑 D 组字错率均值 124%，挑最好一遍 5.6%），空音频率和 v5dev 一样 ~19%（英文参考所致），所以若换 v2ProPlus 要配中文参考 + 挑遍。要用户听页面确认：v5dev 那列是否就是电音、v2ProPlus 是否干净且还像那个声音。
- 10-21 的 25 句结论一句话：开口就停是英文参考跨语种的毛病，中文参考（C）消除；不是我们配错了设置（fp16/fp32、v5dev/v2ProPlus 都复现）。
**IndexTTS2 断句（试听页 `work/qa/index_breaks/index.html`，`tools/index_breaks.py gen|score|page`）**
- 原因定位：现用设置 35% 的遍数有超出标点的多余停顿（如「这就是强化学习」中间停 0.7 秒，一遍里出现 1.78 秒），**主因是参考音：三句原声中间拼了 0.25 秒空白，模型学去了"爱停"**；emo_alpha 0（只降到 20%）影响小。
- 试了：参考间隔 0.14 / 0.06 秒 → 多余停顿 0，但长句逗号处常常不停（0.06 最明显）；自己按逗号分句合成（参考不变）→ 分句处出现 0.8~1 秒长停顿；**参考间隔 0.14 + 分句合成（mid_clause）停顿只在标点处、0.16~0.32 秒，字错率 1.3%，是目前的推荐候选**。耳朵没验，页面等用户听。
- 结论（12-11 用户听完）：电音用 v2ProPlus + 中文参考；IndexTTS2 断句修复暂停（不稳定、慢）。

## 当前切片：A1 白盒占位配音（2026-11-29 总控交；GPT-SoVITS，不精修）+ 音羽样稿（11-28）
- **A1 占位配音做完**：`tools/a1_placeholder.py`（prep / dub / pick 三步），台词取 CampaignLab origin/main 的 `docs/story/plans/a1.md` 全部 `说:` 行，22 句（沃斯 16，播报 1，黑尔 3，普雷斯顿 1，别列津 1；播报 1 句是原版事件 `Aeva_ReinfHavArriv` 不配）；21 句交付到 `work/campaign/zh/A1/CNV_A1_<编号>.wav` + manifest.json + README.txt（谁用哪个参考写在里面）。每句 4 遍、Whisper CER 全 0、没有空音频/开口就停（脚本遇到过短会换种子重出）。**电流声没有自动测，要人听**。另写了 `lines/campaign/a1.json`（占位台词表，让 `campaign_lines.py route A1 --version zh` 找得到：22 句、0 缺录音、5 句黑尔/普雷斯顿/别列津走旧 zh 录音通道）；注意它不是 `sync` 从 flow 脚本生成的，`sync a1` 会把它按 flow/a1.md 重写。
- **A1 战前简报 5 句（11-29）**：同一个脚本 `A1_SET=shell`（先 prep 再 dub 再 pick），沃斯 allied_intel ref_2，事件 CNV_SHELL_I_010100…010500，交付到 `work/campaign/zh/SHELL/`；"目标1/2"合成时念"目标一/二"，字幕文本仍是原文；CER 全 0。
- **超级要塞声线旁白试音 + GPT-SoVITS 配置对照（12-10 总控交）**：`tools/narr_gigafort.py`，产出 `work/qa/narr_gigafort/`（`index.html` 并排试听页、`report.json`、`ablation.json`）。10 句旁白、每遍 3 个版本：GPT-SoVITS v5dev 与 IndexTTS2 清晰度打平（去掉数字句后字错率 1.4% / 1.1%），GPT-SoVITS 把英文专名 AlphaStar 念成 Elfist，推荐 IndexTTS2。对照 A 现配置 / B fp32 / C 中文配音当参考 / D v2ProPlus（`pretrained_models/v2Pro/s2Gv2ProPlus.pth` 已下载，官方 HF lj1995/GPT-SoVITS）：四组都 0/30 空音频或过短，字错率 A 2.6% B 3.8% C 1.4% D 2.7%（全部take均值，不含数字句），6kHz 以上能量占比 0.16/0.16/0.23/0.15%（原声 0.19%，IndexTTS2 0.35%）。**10-21 的电流声和开口就停在这套句子和参考上没有复现**，所以不能说是我们配错了或没配错——要有人听，或把 10-21 那 25 句电影台词按 A–D 各重跑一遍。
- **音羽样稿（11-28）**：`tools/otowa_demo.py`，输出 `work/voice_design/otowa_demo/01..18.mp3` + manifest.json，已交总控；日语巫女吟诵音色用 Qwen3 VoiceDesign + Base 克隆，成品放慢到 80%，没人听过，测量见该目录 `_work/report.json`。

## 当前切片：高帧率插件维护 + DXVK 可选项（2026-11-05 总控交，用户定方案 A："可以，按A做"；"DXVK倒是可以作为可选的add-on"）

材料：总控摸底 RA3-CampaignLab/work/re/fps-unlock-survey.md；源码 ../SAGE-smooth 分支 smooth-on-fix；联机测试方法和脚本 ../SAGE-Unlocked/desync/（bisect.ps1 跑回放找"数据不同步"弹窗、replay_crc.py 比逻辑校验码、UPSTREAM.md 说明；该目录在 .git/info/exclude 里，不进 git）。规则：本仓库只提交不推送；SAGE-smooth 推不推 fork 要有用户授权记录（本节写作时没找到对 1.9.7-cnvoice 这批新提交的授权，**没推**）；不发新版、不上传网盘；录音播放不能让用户听到；不改 CampaignLab 的 plan/ADR/HANDOFF。

**第 1 步（合上游 1.9.6/1.9.7 剩下的）做到哪了**
- smooth-on-fix 已按上游顺序挑进：曳光弹 3127ba3→f975462、阴影贴图可选项 075625e→d0b8800（顺带把注释精简，合并时保留我们的 logicrate 函数和 cnvoice 版本号）、#31 73c5c5d→ba84eee、tw/kw 阴影 + 拉近 zoomin= c990fe8→6ee422a、readme 8355312→901bdb9；最后 ad3a284 把版本改成 `1.9.7-cnvoice`（Unlocker.cs 和 setup.iss 同步）。不挑上游的 1.9.6/1.9.7 版本号提交。**顺序不能乱**：73c5c5d 依赖 075625e。
- 编译通过（`csc` 要用 PowerShell 调，Git Bash 会把 /nologo 当路径）：dll 在 scratchpad `b1\CnCFpsUnlocker.dll`（会话临时目录，可能已没了，重编即可）。
- **测试台冒烟已做（2026-11-05，起义时刻/红警3 1.13 主菜单启动 45 秒，新 dll 四种设置都没崩）**：新 dll（1.9.7-cnvoice）日志 `found` 里 logicrate 三处（0x73F2AD 0x765540 0x79B68F）、floattext、tint、glow、pfxcull、clock、radarfade、fxdelays、shadowmap 都在；tracers、envgate、drawfade 是 tw/kw 的，红警3 本来就没有（missing 里）。`shadowmap=4096` 日志写 `shadowmap 0x91401C 0x913DC5 = 4096`，不设时是 (off)；`zoomin=0.5` 头行写出 zoomin=0.5，但日志不单独列拉近补丁点，补没补上要进游戏拉镜头才看得出，**没验**。对比用的"old"是测试台上原版 1.9.5（sha1 16571E52），不是 cnvoice2。测试台被内容线轮流占着，等锁用 scratchpad 里 waitrun.ps1 的办法（后台循环等 bench.json 消失再跑；脚本 smoke.ps1 带备份还原）。
- **验不了的（没有对应游戏，只能说明）**：曳光弹、tw/kw 阴影、#31 选中高亮都只对泰伯利亚之战 / 凯恩之怒生效，本机测试台只有红警3，合进来的是上游已验证的原样提交，我们这边只做了编译和红警3 不退化检查。
- **#34（红警3 联机/战役聊天消息一发就消失，上游 issue 说"1.9.6 起"）上游没有修复，任何分支里都没有。**怀疑是 1.9.6 的某项特效计时修复（浮字 floattext、drawable 淡出 drawfade、特效延迟 fxdelays、特效时钟）把聊天条的淡出提前了，我们的 cnvoice 版本已经带着这些，所以很可能已经影响红警3。查法：测试台开一局遭遇战，Actions 里 key:13 开聊天、字母键（key:vk，shim 会让键保持 300 ms）、再 key:13 发送，截图看消息是否停留；再用 `skip=floattext` / `drawfade` / `fxdelays` / `clock` 逐项关掉对比，找到后只给那一处加"换算回 30Hz/真实时间"。找不出就写明验不了，并把怀疑写进 issue 报告。

**#34 聊天栏（第 1 步，2026-11-05 结论：修不了，跳过）**：测试台上开 CNVChaos 遭遇战（人是观察者位），key:13 开聊天、key:13 发送，再用 WM_CHAR 发字符（`C:` 临时脚本，已丢），共 3 轮 120 帧截图（每轮 99～116 秒逐秒），屏幕上**从没出现过聊天输入框或消息**——观察者位大概根本不能聊天，或者这套输入够不到聊天框，所以"消息一发就消失"没有复现，也就没法用 `skip=` 逐项二分。要修需要一局"人是玩家位"的遭遇战（Skirmish.ini 的大厅默认是观察者+4 个凶残 AI，改成玩家位要在大厅里点阵营栏，这套点击坐标没人量过），或者战役里能开聊天的关卡。怀疑项仍是 floattext / drawfade / fxdelays / clock 四个（见上），没验证，别当结论。

**第 2 步 联机一致性回归：做完（`tools/fps_regress.py`，一条命令）**
- `pwsh -NoProfile -Command "python -I -X utf8 tools/fps_regress.py"`：30/60/120 帧各回放一遍 `tools/fps_regress/fix120.RA3Replay`（16 分钟、CNV_Chaos 地图、4 个凶残 AI，120 帧录的）到结尾；判据 = 任何截图里没有"数据不同步"弹窗 **且** 看到了结尾的"统计数据"画面。退出码 0 过 / 1 不同步 / 2 没跑到结尾。要点：
  - 默认点回放界面左下角速度条 3x（`--speed 1` 实时，约 17 分钟一遍；3x 约 4.5 分钟一遍，3 个设置总共约 20 分钟）。3x 实测一遍 120 帧：270 秒看到结尾画面，无弹窗。
  - 回放列表那一行靠截图认（`tpl_row_name.png` 对名字形状），不靠写死行号；`--row N` 可以手填。回放要放进 Documents\Red Alert 3\Replays（工具自己复制成 fps_regress.RA3Replay），CNVChaos 模组没了会用 CampaignLab 的 chaos_map.py 重建（地图内容不能变，否则录像失效）。
  - 命令行 `-replayGame -file` 试过，游戏报"加载重播时发生错误"，所以走菜单点击。
  - 自带负向对照：`--dll <新 dll> --ini hide=logicrate --fps 120 --seconds 230` 必须报 FAIL（逻辑率读取被藏起来 = 老版本行为）。结果见下面"验证记录"。
  - 要经过测试台锁：自己等 bench.json 消失；改的 ini/dll 跑完放回。`pwsh -File run_bench.ps1` 的 `-Extra` 以 `-` 开头会被当成参数，要用 `-Command "& ...ps1 -Extra '...'"`。
  - 排障时发现：我临时抄的 run_bench 副本跑到一半会卡死并留下锁和游戏进程（原因没查），别抄副本，直接用原脚本；PowerShell 变量不分大小写（`$Dll` 和 `$dll` 是同一个）。

**第 3 步 发行版兜底：做完（SAGE-smooth 提交 89d6d8a，分支 smooth-on-fix，没推）**
- 找不到补丁点就在日志里写 `OFF ...` / `WARNING ...` 行：找不到 `sched`（节拍调度）→ 整个高帧率关掉、游戏留在 30 帧（`OFF high fps`）；找不到 `logicrate` → `WARNING`（联机/回放会不同步，单人不受影响，因为没法判断是真没有还是特征码对不上，不强关）；`clock` 找不到 → `OFF frameinterp`；`turrets`、平滑曳光弹、`newtick`（批量逻辑，#36 兜底）同理。可见效果类的（floattext、glow…）只出现在 `missing:` 清单里。
- 测试用 ini 新选项 `hide=sched,logicrate,clock,newtick`：假装这些补丁点没找到。测试台冒烟（红警3 1.13 主菜单 25 秒）：hide=sched → 日志写"OFF high fps ... stays at 30 fps"；hide=logicrate,clock → WARNING + OFF frameinterp；hide=newtick → OFF batches，都没崩。
- "界面上说明"（安装器诊断页显示日志里的 OFF/WARNING 行）已在第 4 步一并做完。

**新规则（总控 2026-11-05 转达）**：①开测试台游戏前先拿锁（`python -I ../RA3-CampaignLab/ra3voice/reslock.py acquire bench voice 20 高帧率测试`，用完 release），别长时间霸占——引擎线有探针在排队；run_bench.ps1 自己也会拿 bench.json，所以 fps_regress 每次单独启动游戏时才占锁，但三个设置连续跑约 55 分钟，**跑之前先问总控/看有没有人在排队**。②ADR 0021：两个仓库各有私有远端 `backup`（RA3-ChineseVoice-private、SAGE-smooth-private），**每次提交后 `git push backup --all`**，公开的 origin / fork 不推；别改可见性。③总控同意：代理用 d3dx9_35.dll；DXVK 只从 github.com/doitsujin/dxvk 官方 release 下、ReShade 只从 reshade.me 下，下载不用再问用户（用户原话"需要任何内容直接下载就行，不要停下来"），放进独立的空目录，只在测试台用；日志和安装器说明里要写清插件占的是哪个文件名（d3dx9_35.dll）。

**完整回放（30/60/120，1x）做完，通过（2026-11-05 14:07～15:06，1.9.7-cnvoice dll，`--row 3`）**：三个设置各 1110 秒，全都没有“数据不同步”弹窗、都在 1000 秒看到结尾统计画面（期望 985±45）。日志里 `drop-in DLL ?` 是因为测试台链里是旧加载器（没设 SAGEUNLOCKED_PROXY），不是问题。锁已释放，ini/dll 已还原。此前中断过的那次和负对照的记录见下。

**第 4 步 加载器改名 d3dx9_35.dll + DXVK 可选项：做完（2026-11-05，本仓库提交 6164da3，SAGE-smooth 提交 30ed11f / c2b3da2，都只推了私有 backup）**
- **事实纠正**：红警3（1.13 和 Uprising 1.0/1.1）的 .game 不导入、也不加载 dinput8.dll（导入表只有 d3d9、d3dx9_35、DSOUND、XINPUT1_3 和几个系统 dll；测试台 shim 日志也写 `loaded: dinput8 00000000`）。dinput8.dll 是泰伯利亚之战/凯恩之怒的。Data 里的 xinput1_3.dll 是 Steam 原版文件，DSOUND.dll 是用户的 Tacitus。所以代理改成 **d3dx9_35.dll**（游戏导入它，真的在系统目录，Data 里没有同名文件），d3d9.dll 留给 DXVK / ReShade。总控已同意这个改法，也同意下载（DXVK 官方 release、ReShade 官网，只在测试台用）。
- **SAGE-smooth（分支 smooth-on-fix）**：`dll/proxy.c` 有 `PROXY_D3DX9` 开关（导出表由 `gen_exports.py` 从真 dll 生成 `d3dx9_35_exports.h`，334 个全转发），`dll/build_msvc.bat [d3d9|dinput8|d3dx9]` 用本机 MSVC BuildTools 编（`dll/*.dll` 是编出来的，没进 git）。c2b3da2：代理编译时带文件名，设环境变量 `SAGEUNLOCKED_PROXY`，插件日志第一行写 `drop-in DLL d3dx9_35.dll`（d3d9 / dinput8 同理）。
- **安装器（GUI Installer.cs 和备用 installer.ps1 同步改，ps1 在 PowerShell 5.1 + BOM 副本下真跑过）**：
  - 插件加载器改放 `Data\d3dx9_35.dll`；旧版装在 d3d9.dll 的，`CNVoice_fps.json` 里有哈希，重装/卸载时认出来删掉（只认有记录且哈希一致的，不会误删后来装的 DXVK/ReShade）；玩家自己装的原版插件（无记录但 d3d9.dll 里写着 CnCFpsUnlocker.dll）重装时也换掉它的 d3d9.dll 加载器，免得两个加载器把补丁打两遍；Data 里已有别人的 d3dx9_35.dll 才跳过。
  - 新组件 `dxvk`（kind="dxvk"，默认不勾）：清单（ra3cv.py 的 `DXVK_*` 常量）写死官方地址 `github.com/doitsujin/dxvk/releases/download/v3.1.1/dxvk-3.1.1.tar.gz`（18041512 字节，SHA256 `40565b4a…608`，GitHub API 的 digest 一致，我自己下载核对过）和里面 `x32/d3d9.dll`（7856142 字节，SHA256 `265888c3…497fa`，PE 头是 i386）。安装时只认这个官方地址（不走镜像）、下载后核压缩包和 dll 两层哈希，缓存在 `files\updates\dxvk-3.1.1\`（想离线装把压缩包放进去），.NET 自带 GZipStream 手解 tar 只取出这一个文件（ps1 用 System32\tar.exe，写全路径，因为 Git 的 tar 会把 `C:` 当主机名）。只放 `Data\d3d9.dll`，记 `CNVoice_dxvk.json`（哈希、版本），卸载只删没被换过的。
  - 跳过并提示（不影响别的组件，也不会让整个安装回滚）的情况：Data 里已有别的 d3d9.dll；`SysWOW64\vulkan-1.dll` 不在（32 位 Vulkan 运行库）；下载或校验失败。
  - 故障诊断：d3d9.dll 是我们装的 DXVK / 玩家自己的 DXVK / 别的（ReShade）分别说明，**不再把“别的 d3d9.dll”当冲突警告**；旧位置加载器给黄色提示；读 `Data\SAGEUnlocked.log` 里的 `OFF …` / `WARNING …` 行显示出来（第 3 步兜底的那个"界面上说明"，做完了）；没日志时提示启动一次后看第一行。
  - 假游戏目录验证（`CNVoiceSetup_test.exe --dirs <目录> --components fps,dxvk|none` 和 `--diagnose`，用 scratchpad 里造的假包）：真下载 DXVK 成功并核对哈希；二次安装走缓存（0.35 s）；卸载干净；旧 d3d9 加载器迁移；ReShade 型 d3d9.dll 存在时跳过且卸载不删它；无记录的旧插件被换掉；诊断各条文字正确。界面截图里 DXVK 卡片正常（副标题缩短过一次，防止被省略号截断）。
  - `ra3cv.py`：`FPS_FILES` 换成 d3dx9_35.dll，manifest 加 dxvk 组件，来源说明.txt 写了加载器改名和看日志的方法；`third_party/sage-unlocked/` 里换成新的 d3dx9_35.dll 和 1.9.7-cnvoice 的 CnCFpsUnlocker.dll（旧文件留在 `old/`；该目录不在 git 里）。`installer/README.txt`、`docs/article/xiaoheihe.md` 里提 d3d9.dll 的句子已改。**`FPS_SOURCE` 现在是 `…/commit/c2b3da2`，只在私有 backup 上，公开的 fork 没有——发版前要用户授权把 smooth-on-fix 推到 fork，再换成完整哈希**（GPL 要求源码可取得）。tests/test_pipeline.py 22 项通过；**没有重新打发行包**（`ra3cv.py` 的打包没跑，不发布）。
- **测试台实测（2026-11-05，锁按规矩拿放；`run_bench.ps1` 默认静音、窗口停屏幕外，全程没出声；脚本 scratchpad 的 `bench_dxvk.ps1`，已丢，思路：整套文件备份 → 每轮换文件 → 还原 → 逐文件哈希核对，"与快照不同的文件 0 个"）**：
  - 基线（测试台原样：shim → d3d9_next.dll 旧加载器 → 1.9.5 插件）：45 秒主菜单 119～120 fps。
  - **d3dx9_35.dll 加载器（拿掉 d3d9_next.dll）**：日志 `1.9.7-cnvoice, drop-in DLL d3dx9_35.dll, fps=120`，logicrate / clock / floattext 等都在 found 里，粒子着色器 `hooked`、60 秒后 `vertex shaders 658, edited 42`，fps 119～120。**能被游戏加载，补丁正常。**
  - **插件 + DXVK 3.1.1**（DXVK 的 d3d9.dll 放在 shim 后面当 d3d9_next.dll）：DXVK 日志写 `DXVK: v3.1.1`、设备 RTX 5060 Ti、Vulkan 交换链 1280×720 IMMEDIATE；fps 119～120；菜单截图和不带 DXVK 的那轮几乎一致（逐像素平均差 1.2/255，菜单本身有动画）；粒子着色器同样 658 / 42（日志末尾多一句 `no code hook`：官方 d3d9 的设备函数表要打代码钩子，DXVK 的走函数表槽位那条路，不是问题）。
  - **插件 + ReShade 6.8.0**（从 reshade.me 的安装包里取 ReShade32.dll，当 d3d9_next.dll）：ReShade 日志初始化成功，fps 119～120，没崩。
  - **真实摆法（没有 shim）**：Data\d3d9.dll = DXVK（或 ReShade），d3dx9_35.dll 是插件，各跑 45 秒都活着、插件日志正常、DXVK 日志建好 Vulkan 交换链；没有 shim 所以没截图、没 fps 行，只能说"能起来不崩"。
  - **没测**：DXVK + ReShade 同时（ReShade 对 DXVK 得走它的 Vulkan 层，那要写注册表，属于改系统设置，没做）；真人玩一局的观感和 DXVK 的好坏（用户自己试，安装器文案已经写成"可选、不合适就取消勾选"）；Linux/Proton（本来就带 DXVK，勾 DXVK 没意义，安装器只在 Windows）。
  - 下载的原始文件：`work/dxvk_dl/`（tar.gz、解出的 x32/x64 dll）、`work/reshade_dl/`（安装包 exe 和解出的 ReShade32.dll），在 work 下被 git 忽略，不用时可删。
- **剩下**：①（完整回放已通过）；②发版前：fork 授权 + 换 `FPS_SOURCE` + 重新打发行包（按原来的发版流程；installer 要重编，`tools/build_installer.py`）；③#34 仍然没修（要"人是玩家位"的遭遇战才能复现，见上）。

## 当前切片：通讯画面试验（说话头像 + 全屏过场，2026-11-01 总控交的；下载许可是用户亲口给的，H3 那项除外）
- **口音驱动两个模型都跑通了（2026-11-02）**，试听页 `work/cutscene_probe/index.html`（视频在 `video/`，数字在 `results.json`，脚本 `tools/cutscene_probe.py`、`tools/cutscene_probe_page.py`）。沃斯定妆照 + 她 A4 的 2 句中文 2 句英文，输出 288×288 / 24 fps，RTX 5060 Ti 16 GB：
  - **InfiniteTalk**（Wan2.1 14B Q4_K_M + InfiniteTalk Q4_K_M + lightx2v 6 步，480×480 生成，块交换 20）：每段 7.3～8.8 分钟（首段含冷加载 437 s），显存峰值 11.9～12.4 GB（整卡，含桌面约 2.3 GB）。头动和表情更丰富，偶有半闭眼帧；成片比音频多约 0.6 s。
  - **EchoMimicV3 Flash**（1.3B，8 步，512×512 生成）：每段 5.7～7 分钟（首段 418 s），显存首段 14.0 GB、之后约 10 GB。画面更稳、头几乎不动；成片长度等于音频。
  - 嘴型对不对、哪个更好看，**要人看试听页**（静帧只能看出两者画质都够、人脸没崩）。
- **A4 说话头像已交付（11-02，用户选了 InfiniteTalk，总控挑了 10 句）**：`work/campaign/{zh,en}/A4/video/CNV_A4_{008,010,020,021,025,033,034,050,082,095}.mp4`（总控改名单：打仗时说的 043/064/076/085/090 不进游戏，已做的留着）（288×288、24 fps，片长截到等于音频，带音频轨；每语言各 10 段，3.5～10.5 分钟/段）。命令 `python -X utf8 tools/cutscene_probe.py campaign <lang> A4 <id...>`（要先开 ComfyUI，已做过的自动跳过）。
- **A4 补配 11 句已交付**（关卡线 sync 后新增/改字：zh 沃斯 8 句，en 11 句；`lines/campaign/a4.json` 里的 `text.en` 是我写的，未提交）。
- **MiniMax H3 本地能跑，而且不慢（11-02 二次试跑）**：上次"一步 21 分钟"的真正原因是 **PyTorch 是 cu128**——ComfyUI 的 comfy-kitchen CUDA 加速内核要 cu130 以上，否则整个量化矩阵乘走慢速 eager 路径；不是显存+内存换入换出（证据：w6a8 1344×768×124 的 1251 s/步 与 INT4 832×480×73 的 139 s/步，比值≈token 数之比；换 cu130 后同配置 5.1 s/步）。**新环境 `third_party/comfyui/.venv_cu130`**（torch 2.9.1+cu130，其余包与旧 `.venv` 同版本；旧 `.venv` 是 InfiniteTalk 用的，别动）。H3 用 cu130 环境，说话头像两个模型没在 cu130 下测过。
  - 模型：`Winnougan/MiniMax-H3-INT4_Convrot_ComfyUI` 的 `minimax_h3_fl2va_pruned-w4a8_convrot_pruned.safetensors`（12.54 GB，整个装进显存，"loaded completely"），文本编码器仍用 Comfy-Org 的 nvfp4_awq（15.7 GB，先编码后被换出），VAE ×2 + turbo 8 步 LoRA；纯文字生成。旧的 w6a8（15.98 GB）还在 models 里，不用可删。
  - 结果（RTX 5060 Ti 16 GB，turbo 8 步）：480p 832×480、73 帧（3 秒）：cu128 20.8 分钟（138.8 s/步）→ cu130 **72.7 秒（5.1 s/步）**；720p 1280×704、124 帧（5.2 秒）：**6.9 分钟（43.6 s/步）**，显存峰值 15.5 GB，内存峰值 23 GB（整机口径）。画质都很好（雪祭会场、冰雕、摊位、人群、车队），视频带模型自己生成的音轨（要丢掉）。成片在 `work/cutscene_probe/video/h3_*.mp4`，对比页 index.html 已加。
  - 命令：`python -X utf8 tools/cutscene_probe.py h3 <标签> <unet 文件名> <宽> <高> <帧数> [步数]`（要先用 `.venv_cu130` 开 ComfyUI；帧数取 17k+5：73=3 秒，124=5 秒）。注意：开新 ComfyUI 前确认旧进程已杀，否则请求会打到旧实例（相同 workflow 会瞬间返回缓存结果）。
  - 许可证：用户定了只在国内发布，地区限制不挡；公开发布的生成视频要标注为 AI 生成。
- **环境坑（都已修，别再踩）**：HF 的 xet 下载通道在本机会卡死 → 用 `work/logs/dl_curl.sh` 这种 curl 续传（`-C -`，某条连接变慢就 kill 重连）；venv 里 torchaudio 被装成 2.11 → 已换 2.7.1+cu128；transformers 5.x 让 wav2vec2 `hidden_states` 为空 → 降到 4.57.3，同时 huggingface-hub 0.36.2、diffusers 0.35.2；EchoMimic 节点自己改了三处（`__init__.py` 给 mediapipe 加垫片、`wan_transformer3d_audio_2512.py` 的 `.dist` 容错），另装了 librosa/soundfile/decord。ComfyUI 启动要在 Bash 里直接跑 `.venv/Scripts/python.exe main.py`（PowerShell 下 venv 的 python 会报引号错）。GPU 锁已放掉。
- 注意：用户可能在玩游戏，显卡先看 `nvidia-smi`。长命令放后台。

## 前一个切片：A4 国际版（2026-11-01，接在下面"口音强度"之前，那一节的"下一步"作废）
- **参考音色的结论**（用户 11-01 听完）：真人语料（GLOBE_V2）和情感输入对照都否决了，**原创角色继续用 VoiceDesign 造的音色**，见 `docs/voice_corpus_survey.md` 开头。口音继续不做（"accent_trio 看结果写 accent.json"那步作废）。别再提公开语料；志愿者配音是以后的事，`work/voice_corpus/roles.json` 的参考音是可替换的。语料数据在 `work/voice_corpus/`（GLOBE 6 个分片约 2.7 GB，用不上可删）。脚本 `tools/corpus_refs.py`、`tools/corpus_emo_test.py` 已提交。
- **做完的（第 1 步）**：`docs/campaign_voice.md` 第 7 节"多语言：字幕语言和配音语言分开"。代码在 `tools/campaign_lines.py`：`FACTION_LANG`、`cast_factions()`（读 cast.md 阵营列）、`voice_lang()`、`spoken_in()`；`todo/current/status` 只算该语言里有人说的句子，manifest 每项带 `voice_lang`；`dub/pick --lang 非 zh` 现在会报错退出（`need_own_voices`），等第 3 步接上各语言声线再放开。测试 `tests/test_campaign_lines.py`。已和关卡线（`local_3846ee54…`）对过接口，它那边的假设基本对。
- **11-01 夜更新（ADR 0013 落地、英语配完）**：配音语言改按角色分（CampaignLab `docs/adr/0013-voice-language-by-role.md`，`docs/campaign_voice.md` 第 7 节已重写；`campaign_lines.py route <关> --version zh|intl` 查每句播哪条）。用户已挑音色（`chosen_en.json`：司令 3、沃斯 2、科尔 2、播报 2、冰幕工兵 0，路线 IndexTTS2；ru/ja 也有 `chosen_ru/ja.json`，路线是 Qwen3，只做试验，没正式配）。**A4 英语 65 句 + 冰幕工兵 46 句已配完**：`work/campaign/en/A4/`、`en/ICEENG/`（16 位单声道 wav + manifest.json），Whisper 校对 111 句最大 CER 0.15（ICEENG_023 "Brr... I mean, roger."），其余全 0。zh：沃斯 46 句、播报新句子、冰幕工兵 46 句（ADR 后不再带口音，已把 ice_engineer 从 `accent.json` 去掉，备份 `accent.json.bak_adr0013`）。**没提交 CampaignLab、没动 Mods**。下一步：等关卡线构建 CampA4En；需要时 ru/ja 正式配音按各自的 `chosen_*.json` 接着做（`dub qwen --lang ru`，没有 S1/J7 的 ru/ja 译文就先译）；S1/J7 里黑尔、普雷斯顿、施泰因的 en 音色还没造（`voice_lang.py` 的 `LANGS['en']['chars']` 里加描述）。
- **（旧）进度（11-01 晚，第 2 步翻译做完、第 3、4 步做到试听页）**：
  - 翻译：A4 69 句、冰幕工兵 46 句都有 `text.en`（`campaign_lines.py translate en <json>` 写入；"小指挥官"译 little Commander、鬼王 King Oni、冰幕工兵 Ice Engineer）。S1/J7 里试验用的几句有 `text.ru`/`text.ja`/`text.en`。
  - 声线：`tools/voice_lang.py`（各语言的角色描述、试配句在 `LANGS`；design / trial / page / choose）。英语 5 个角色（司令、沃斯、科尔、播报、冰幕工兵）各 4 个新造音色 + "中文音色说英语"，每个候选配 2 句，IndexTTS2、Qwen3 各一遍，页面 `work/voice_design/en/index.html`，**等用户挑**，挑完 `voice_lang.py choose en id=k:route ...`（写 `chosen_en.json`、`route_en.json`）。`campaign_lines.py dub/pick --lang en` 已接好，选完才放开（`need_own_voices`）。`voice_design.py` 的 clone/index/Scorer 已按语言取参数（Whisper 语言、英文用字母 CER）。
  - 俄、日：Qwen3 VoiceDesign 造了 4 个候选（俄：别列津、卡佳；日：千岁、帝国播报），页 `work/voice_design/ru/index.html`、`ja/index.html`。**试配没做完**（总控 11-01 要显卡让给 LoRA 微调，已停）：俄语别列津 3 句配完，卡佳只配了 0 号候选的 2 句，日语一句没配。续做：`qw=third_party/qwen3-tts/.venv/Scripts/python.exe; $qw -I -X utf8 tools/voice_lang.py trial ru qwen`、`... trial ja qwen`（有就跳过，断点续配），再 `page ru|ja`。IndexTTS2 不支持俄日语，没试。**要显卡先问总控。**
  - 还没做：英语正式配音（`dub index|qwen --lang en`、`pick --lang en`，A4 65 句 + 冰幕工兵 46 句）；自动检查（Whisper）没跑，也要用显卡。
- **（原）下一步（用户 11-01 定，总控转的）**：
  1. 翻译：A4 全部台词（`lines/campaign/a4.json`，每句加 `text.en`；播报里 4 句用原版的不用译）和冰幕工兵 46 句（`lines/campaign/u_ice_engineer.json`）出英文，照术语表和 cast.md「各国角色说话习惯」，口癖按英语重写；单位语音组不要字幕。苏联（ru）、帝国（ja）：A4 没有这类角色，拿 S1（别列津、卡佳）、J7（千岁、黑田）流程稿里几句做试验。
  2. 英语配音：声线用 VoiceDesign 英文描述造（`pilot.json` 的 `instruct` 里有英文版），放 `work/voice_design/en/<角色>/ref_k.wav`，选定写 `chosen_en.json`，做一页让用户挑（和中文音色同一个人设，音色可不同）。然后在 `campaign_lines.py` 里按语言取声线、放开 `need_own_voices`，`dub index --lang en`、`pick --lang en`，交 `work/campaign/en/A4/` 和 `en/ICEENG/`（16 位单声道 wav + manifest.json）。
  3. 俄语、日语试验：先试 IndexTTS2、Qwen3 对俄语、日语的效果，再找许可证允许、带年龄标注的真人语料（但注意：真人语料路线在中文被否决过，俄日语只用来做试验，不要默认采用）。**下载前停下来报告文件名、来源、大小，要注册账号的写明（只能用户自己注册）。** 做成试听页。
  4. 完成后报告试听页路径。不提交 CampaignLab，不动 Mods。
- 坑：Bash 里别 `cd` 进子目录（工作目录会漂移，用绝对路径）；长 heredoc 里带引号容易被工具拒，写文件再运行；`shared/locks/` 里的显卡锁多是死进程留下的，先查 pid 再信；生成的 html 用系统浏览器打开。

## 当前切片：A4 配音，口音强度（2026-10-31）
- **目标**：给 RA3-CampaignLab 的自制战役配音，先做 A4，让 A4 试玩版有完整配音。不依赖现有素材（用户 2026-10-26 定）。**不装进 Mods，关卡线统一装。**
- **口音的来龙去脉**：用户 10-30 先说"不做口音"，听了母语参考音对比页后改口"还不错，就是用力过度"。做法：说话人参考音 = 标准参考音 + 一段母语样本（`tools/accent_levels.py`，0 标准、1 轻、2 中、3 重）。用户的选择（10-31）：沃斯 3（合格）、黑田 2（调到 3 反而听不出）、冰幕工兵 2（不够明显）、司令 3（还是不够明显）。已写进 `work/voice_design/accent.json`（`campaign_lines.py dub` 会读它，改了配置的角色会被识别为要重配）。
- **正在查"口音不够明显"的原因**（总控转用户的要求）：
  - `tools/accent_trio.py`（司令、黑田、工兵）：母语样本换成约 10 秒、三句话的更长的版本，另外用 VoiceDesign 新造口音很重的母语样本；再试把口音放在 IndexTTS2 的**情感**输入、说话人输入仍用标准音色（猜测：参考音全是母语时，模型把它当成换了个人而不是同一个人带口音）。5 档：0 标准、A 混合、D 母语（新造）、E 口音放情感 α0.6、F α1.0；每档一短一长两句。页面 `work/voice_design/accent_trio/index.html`，用户会复制"口音更明显 ..."。
  - `tools/accent_engineer.py`：工兵单独的一页（长样本、新造样本、短句长句），`work/voice_design/accent_engineer/index.html`。
  - 两条在 `work/logs/accent_engineer.log`、`accent_trio.log`，**一个接一个自动排在显卡队列里**（还排着：沃斯的 A4 台词按 3 档开配，日志 `dub_a4_intel.log`）。
- **配好的**：冰幕工兵 46 句（标准普通话，默认 0 号音色）和 A4 的 4 句新播报，在 `work/campaign/zh/ICEENG/`、`work/campaign/zh/A4/`，每关带 manifest.json，单位语音每句带 group（事件名 `CNV_IceEngineer_Voice<类>`）。冰幕工兵要按它的口音档重配，等口音定了再说。
- **单位语音的做法**：三种做法试听页 `work/voice_design/unit_style/index.html`（A 纯普通话 / B 夹英语词 / C 无线电滤波）。我推荐 A（原版 mod 里单位语音都是标准普通话，不夹外语）。用户还没回话。
- **科尔（ft_security，美国人）**还没有母语样本：已加进 `accent_levels.py` 的 CHARS，要补一轮（`native`、`mix`、`gen` 都会跳过已有的），再把他的档写进 `accent.json`，才能配 A4 的他的 4 句。司令（allied_commander）的 11 句、播报的新句子也在 A4 的待配里。
- **音色**：14 个用户已挑（`chosen.json`），冰幕工兵 0 号默认。
- **接口**（`docs/campaign_voice.md`）：语音包 `RA3-CampaignLab/experimental/voice/pack.py`，`make(['A4', 'ICEENG'])`，14 个事件本机编译通过；测试台验证过任务对白（音频从 static.12 读、字幕自己出来、HAS_FINISHED_AUDIO 触发）。关卡线接 Mission.voice，单位线已接好冰幕工兵的事件名，开关等关卡线装包后通知它再开。
- **A4 台词**：策划线已定稿（83b9072），`campaign_lines.py sync a4` 同步过，65 句有声线 + 4 句播原版。
- **命令陷阱**：`dub` 用 IndexTTS2 / Qwen3 的 venv 跑，`pick` 和 `page` 必须用**系统 python**（要 pypinyin，两个模型 venv 里没有）。
- **下一步**：看 `accent_trio` 和 `accent_engineer` 的结果页，把用户选的档写进 `accent.json` → 补科尔的母语样本 → 配 A4 剩下的台词（司令 11、科尔 4、沃斯已在跑）和冰幕工兵 46 句 → 试听页给用户 → 通知关卡线（A4）和单位线（冰幕工兵）。
- **验证**：Whisper CER（带口癖的句子例外）+ 离参考音的音高，然后用户在试听页拍板。显卡任务先查锁，再按 `shared/gpu_limit.json` 限流（70% / 10 GB），一次只跑一个。
- **已发布**：v1.1.4（GitHub latest）。玩家报问题时，下一个补丁照样 `ra3cv.py patch --base 20261017-0012 20261013-1101`（见「发补丁」）。
- 直播工具已收编，等战役全部做完才用，暂不投入（见「直播工具」）。

## 发布渠道（长期有效）
- 网盘：夸克 https://pan.quark.cn/s/61c5ce2c6548 （合作）+ 百度，由用户换文件，链接不变。N 网页面 https://www.nexusmods.com/commandandconquerredalert3/mods/16 ，文案在 docs/publish/N网页面.txt（内置浏览器过不了 Cloudflare，由用户在 Edge 里建）。
- B 站：BV1tGpr6REsK；更新时发动态，并在置顶评论（320645749168）下回复。
- 小黑盒：只允许 N 网分发 mod。文章（193661933）正文和评论里不放任何下载指引；不带网址的"去 N 网搜索 RA3 Chinese Voice-over"可以置顶，带网址的置顶会被判"不符合规范"。更新不再发小黑盒（用户定）。
- 已定不做：TEMP_ 占位语音（约 36 句红警2 英文）不配；过场停顿压缩不采用；画质探索（AI 放大贴图、PBR 着色器、后期增强、RTX Remix）2026-10-14 结束、不做进产品，经验和 RTX Remix 中间层在 RA3-CampaignLab（`docs/plan.md`、`experimental/rtx-remix/README.md`）。

## v1.1（2026-10-17 已发布）
- GitHub Release v1.1（latest）：三个完整包 RA3-CNVoice-v1.1-{full,ra3,uprising}.zip + SHA256SUMS.txt + 补丁 `patches/20261017-0012/` 全部 142 个文件（含 manifest.json、patch.json）。线上 latest manifest 已核对与本地一致。
- 完整包是**新 base**：build 20261017-0012（`ra3cv.py release`，不带 --from-patch），索引 `releases/20261017-0012.json`。补丁 20261017-0012 是对 base 20261013-1101 的累积补丁，给装 1.0 / 1.0.1 / 1.0.2 的玩家；两者 build 号相同，安装器按 base 选补丁，无冲突。
- 内容 = 下面「1.0.2 之后已改」全部 + 安装器按长度和 sha256 复用缓存里的同名文件（不再重复下载）+ 安装器 2026-10-14 那批修复 + 试听索引偏移。TEMP_ 占位语音用户决定不配。
- **下一个补丁一次带两份（2026-10-17 已支持）**：`ra3cv.py patch --base 20261017-0012 20261013-1101 --version 1.1.x --notes "…"`。一个 `patches/<build>/` 里每个 base 一条 manifest 条目：组件包文件名带 base（`ra3_<base>_CNVoice_patch_X.big`），语音长度表两条共用；第二条的 build 是 `<build>.<base>`（安装器按 build 分缓存目录，且任何更晚的时间戳都排在它后面）。已验证：真实 dist 空跑时老玩家那份与已发布 1.1 补丁逐字节一致、1.1 那份为空；v1.0 时期和当前安装器在本地假服务器上都只取自己 base 的那条（scratchpad/guitest/multibase_test.py）。补丁文件夹不再写 patch.json，`earlier_patch_entries` / `release --from-patch` 改读各文件夹的 manifest.json。
- `releases/` 里两个已发布的索引（1101、0012）已进仓库；`patches/` 含音频不进仓库，但**必须留在本地**：cmd_patch 要读同一 base 下以前补丁的 .big（earlier_patch_entries）。
- 网盘已由用户换成 1.1（N 网待确认）。B 站：动态 https://t.bilibili.com/1260086427628077077 + 置顶评论（320645749168）下回复 rpid 320989712512；小黑盒按用户意见不发。文案 docs/publish/v1.1公告.txt。

## 配音质量工程化（2026-10-17～21，结论已定）
- 抽检：`tools/qa_sample.py`（固定种子随机抽句、人标标签，英文改用按演员开口截的 movie_clean）。r1：过场 100 句，缺陷约 15%（语气不对 8、音色不像 4、停顿怪 3；"念错"多为抽检页英文片段截错，已排除）。标签 work/qa/r1/labels.csv。
- 自动裁判检验（AUC，0.5=瞎猜）：现有 CER/停顿/时长 ≈0.5；`tools/qa_features.py`（对演员：时长、音高、起伏、响度起伏、亮度"用力程度"、声纹、尾音）最高为亮度 0.77；`tools/qa_emotion.py`（emotion2vec+；无效，模型和独立环境 emo-venv 已删，重跑需 `uv venv --system-site-packages` + `pip install funasr`）≈0.5～0.63。
- 力度试点 `tools/pilot_effort.py`：40 句"比演员亮 >5 dB"重生成并按接近演员挑选，盲听新 13 / 旧 21 / 平 6 → 力度/音高匹配≠语气对，方向放弃。配对结果 work/qa/pairs_effort.csv。
- 短句试点 `tools/pilot_short.py`（sfs01）：拆块拼接不可用；口语短句整句生成更稳但感情偏平；发布版感情最好。只适合作为问题句的补救候选。
- 联机不同步（2026-10-19 玩家反馈：联机平台合作 PVE，对方没装补丁，中途必不同步）：配音包不含逻辑数据，不改版本号；起义时刻没有联机；对战地图没有等声音的脚本条件。原版战役有 `HAS_FINISHED_AUDIO` 条件等 257 句对白 / EVA 播完（`tools/sync_lock.py` 从游戏 Maps*.big 扫出 → `sync_lock.json`，教程关单人跳过），每台机器用自己 audio.bin 里的时长判断 → 时长不同就剧情错开、锁步不同步。**修法（1.1.2）**：打包时这些句子由 `ra3voice/fitlen.py` 对齐到原版长度（短的补静音；长的先剪首尾静音再 WSOLA 加速，23 句加速 ≥5%，用户试听 `tools/synclock_page.py` 认可）。以后改动这些句子照样自动对齐；地图/补丁变了重跑 sync_lock.py。尚未双机实测。截图在 work/desync/。**高帧率插件 SAGE-Unlocked 1.9.5 确实会让联机不同步**（2026-10-23 评论反馈，单机录像查实）：游戏逻辑用"渲染帧率 × 0.5"当逻辑帧率（1.13 的 0x765540 等 3 处，1.12 和起义时刻也有），插件把它一起改成了 120，于是帧率设置不同（或一边没装插件）就算出不同结果。修复在 Documents/RA3Modding/SAGE-Unlocked 分支 fix-logic-rate，已提 PR https://github.com/TheeHorse/SAGE-Unlocked/pull/35（2026-10-24，fork 77652189/SAGE-Unlocked），v1.1.3 起安装包里带的就是修复版（见下面 v1.1.3）；作者发了含修复的新版后再换成官方版；验证过：修复版 120 帧录的 16 分钟录像，原版回放和修复版 60 帧加卡顿回放都能对到底。方法和脚本在该仓库 desync/（录像带每 45 帧的逻辑校验码，回放对不上会弹"数据不同步"；测试图是 CampaignLab 的 CNVChaos mod）。
- 念错检测（`tools/qa_audiollm.py`，Qwen2.5-Omni-3B，系统 Python）：A/B 二选一提问无效（总答 B）；不给文字、让它把听到的写成拼音（`free`）有效：测试集 `tools/misread_bench.py`（18 念错 / 68 念对）抓到 14/18，误报 12/68；只在听到的是该字另一正规读音时报警可降到约 11/18、2/68。用户决定不做全量扫描：配音视为成品，念错靠评论区；有人报某字念错时，用 `free` 把含该字的句子全查一遍。
- GPT-SoVITS v5 对比（2026-10-21，`tools/gsv_ab.py`，独立环境 third_party/gpt-sovits/.venv，Python 3.12 + torch 2.7.1 cu128）：v5dev 零样本，英文原声当参考（要求 3～10 秒 + 英文文本），声纹最低的 20 句（≥8 字、原声 ≥2 秒）+ 5 句对照，每句 4 个版本按 pick.py 的标准挑。盲听 24 句：音色 现版 13 / v5 9 / 平 2，语气 现版 10 / v5 12 / 平 2，两者基本打平；用户反馈 v5 常有电流声，个别句更像原版。另外约 1/4 的生成刚开口就停（空音频，换种子重试），R_jfs04_05 换 6 个种子仍念不出。结论：v5dev 不替换。v5pro 出来后：下载 `gsv-v5-pretrained/s2Gv5pro.pth`（名字以实际为准）→ `dub <tag>` → `page v5dev <tag>`，页面会多一栏。结果 work/qa/gsv_ab_v5dev*.json。
- IndexTTS 2.5 对比（2026-11-08）：2.0 与 2.5 同参考音、同 20 句（武士 4、多音字 5、普通 11）各 3 遍。机器指标 2.5 不差：每遍快约 28%（1.5 对 2.1 秒），Whisper 可用遍数持平 48/60，音色更低更不尖（武士 2～5 kHz 占比 6.4% 对 14.6%，音高 247 对 303 Hz，原版约 265）；多音字原文直给会把"中弹"读成 tan（6 遍错 4），改用 2.5 标注写法 `中<弹|DAN4>` 15 遍全对。**用户盲听 2.0 16 : 2.5 4（平 0），结论：不换，继续 2.0。**用户听感：杂音、破音多，个别句语气准。上游已知：index-tts#801（FP32 盲测 2.0 胜 5/6，排除精度原因）、#781（2.5 破音、AI 感重），维护者都没回复；以后看到修复再重测。 2.5 只赢了 #8 伤得多重、#15 我们可不好惹、#19 我需要修理一下、#20 需要我效劳吗。2.5 模型已于 11-08 按用户要求删除（重测时从 HF IndexTeam/IndexTTS-2.5 下 gpt.pth、codec.pth、s2mel.pth 等新文件约 4.3 GB，其余与 2.0 相同，可链接 checkpoints/ 的 hf_cache 和 qwen 目录），数据和答案在 work/qa/tts25/（scores.csv、blind_key.json、scripts/）。
- 帝国武士"刺耳"（2026-11-01 B 站反馈，数据见 scratchpad warrior/clips.csv，脚本 analyze.py）：不是技术问题——无削波，齿音 5～10 kHz 仅 0.3%，编码前后 2～10 kHz 差 <0.1 dB，响度与英文原版对齐。和其他帝国步兵比，武士 2～5 kHz 占比最高（21%，其他 6～15%），但英文原版同样是 21%（EQ 照原版拷的）；差别在音高约高 1.8 个半音（约 290 vs 265 Hz）、峰均比低约 2.4 dB（更"满"）。最刺的短句：VoiMoveb、VoiMovAttc、VoiSelecta、VoiMovea、VoiAttackd。**处理（用户试听 work/qa/warrior/ 选 C）**：fx 预设 P6 = 降 1.5 个半音 + 3 kHz 压 3 dB（ra3voice/fx.py 新增 peq），units.json empire fx `{"JUImper_": "P6"}`，`tools/fx.py apply empire --only JUImper_*` 已重做 voices/empire 的 49 句（2～5 kHz 中位 21%→11%，时长不变；旧版备份 work/qa/warrior_before/）。**还没构建、没发补丁**，随下一次补丁发。
- 结论：客观缺陷（念错、多音字、串人、残留英文、音量、口型时间）可自动化；"语气"目前只能人判，工程化方向是机器生成+初筛、人在快速挑选页批量拍板，并积累标签做未来裁判模型的评测集。

## 原创角色配音：流程已定（2026-10-27 试点）
- **流程**：Qwen3-TTS VoiceDesign 按文字描述造音色（每角色 4 个候选，`--takes`）→ 用户在挑选页定一个 → 用这段造出来的参考音配台词。整条链不用任何人的录音。工具 `tools/voice_design.py`（用法在文件头），角色描述和台词 `work/voice_design/pilot.json`，选中的音色 `work/voice_design/chosen.json`。
- **配台词默认走 IndexTTS2**（造出来的参考音当 `spk_audio_prompt` 和 `emo_audio_prompt`，`emo_alpha` 0.6，台词过 `dub.tts_text` 的多音字表），**黑尔例外走 Qwen3-TTS Base 克隆**（`create_voice_clone_prompt` 用参考音 + 参考句，ICL 模式）。
- 盲测（试点 3 个角色 × 5 句，每句 3 遍，Whisper CER + 停顿 + 离参考音的音高挑一遍）：「更像这个人物」IndexTTS2 10 : Qwen3 5，「语速更合适」9 : 2（平 4）。守陵老将 Qwen3 把语速从参考音的 2.7 字/秒拉到 3.7，"缓慢庄重"没了，IndexTTS2 保住 2.8；情报官 IndexTTS2 4 : 1；黑尔人设 Qwen3 4 : 1（更像发布会腔），语速 IndexTTS2 3 : 1，两条路线都比参考音快（4.2～4.3 对 3.6 字/秒）。
- 坑：IndexTTS2 偶尔生成"Whisper 听写全对、但几乎没有浊音"的一遍（气声或破音，黑尔第 3 句 3 遍里有 2 遍）；只按 CER 挑会挑到它，所以挑选时加了离参考音音高的罚分（`PITCH_PENALTY`），浊音帧不到 20% 当差一个八度。
- 环境：`third_party/qwen3-tts/.venv`（Python 3.12.15 用完整路径建：uv 的 3.12 次版本链接坏了；torch 2.7.1 cu128，qwen-tts，无 flash-attn，用 sdpa），模型在 `third_party/qwen3-tts/models/`（VoiceDesign、Base 1.7B 各 4.3 GB，另有一份用不上的 Tokenizer-12Hz 651 MB：模型目录自带 speech_tokenizer）。缺 SoX 的警告无害（只有 25Hz 分词器用）。生成的 html 页要用系统浏览器打开（内置预览把页面转成快照，旁边的 mp3 加载不到）。
- 11 个角色 10-27 都选过音色（`chosen.json`）。和关卡线的角色表有出入的就改描述重造：先把该角色目录挪进 `_old/`，因为 `design` 会跳过已有的参考音。`choose` 合并写入，`refpage` 只列还没定的角色。pilot 的 `lines` 只是试听句，正式台词走 `campaign_lines.py`。
- 以后要做"视频通话式过场"（2026-10-14 提过，没做）：虚构人物 + 我们的配音 + Wan2.2-S2V（Apache 2.0）对口型。MiniMax H3 不能用：它的许可证排除美国（用户在美国），也禁止冒用他人形象。下载模型、占用显卡前都要先问。
- **口癖要写进台词文本**（用户 10-27 听出来的）：描述里写"结巴"，模型只会让声音听起来紧张，并不会真结巴。要结巴就写成「先、先生……抱、抱歉」。黑尔下属的参考句已照此重造，旧的 4 个在 `work/voice_design/_old/hale_aide_v1/`。正式台词也一样：结巴、喘气、拖长音这类口癖都写在文本里。Whisper 听写会把重复的字当口误抹掉，所以这类句子的 CER 偏高是正常的，不能按 CER 淘汰。

## 直播工具（2026-10-18 做，2026-10-26 收编进仓库，暂不投入）
- 来源：已归档会话「红色警戒3直播」（local_053557f3）。用途：B 站直播间 21933606（直播姬推流）里，用帝国 EVA 音色把弹幕播报出来。
- 流程：`tools/live_danmaku.py` 收弹幕 → `work/live/faq.json` 13 条关键词常见问题，命中就播 `work/live/tts_preview/<id>.wav` → 没命中的每 20 秒一批送 DeepSeek（`tools/live_digest.py`，deepseek-flash 非思考，密钥在 .env）分成问题 / 闲聊 / 垃圾 → `tools/live_queue.py` 排队（常见问题 > 新问题 > 气氛；同题冷却 180/240 秒；排队超 90 秒丢弃）→ `tools/live_tts_server.py`（IndexTTS venv，127.0.0.1:8788，走 throttle）实时合成 → `tools/live_play.py` 播到 Voicemeeter AUX Input，直播姬采集。一键入口 `start_live.bat` → `tools/live_launch.py`（先拉起合成服务、放"系统已就绪"确认线路，再进房间），桌面快捷方式「红警3直播播报.lnk」。辅助：`tools/live_play_server.py`（8787 试听页）、`tools/live_tts.py faq [id…]`（离线合成常见回答）。`work/live/cover_*.png` 是 3 张直播封面草稿。
- 验证：10-26 复跑 `live_danmaku.py selftest`、`live_faq.py test`（31/31）、`live_queue.py demo` 全过；依赖、密钥、Voicemeeter、快捷方式都在。当时连过真实房间（认证 code=0）、模拟弹幕跑通全流程；**没有正式开播实测的记录**。
- 13 条常见回答的预合成音频都在 `work/live/tts_preview/`（不进仓库）；改了 faq.json 的回答要用 `third_party/index-tts/.venv/Scripts/python tools/live_tts.py faq <id…>` 重合成。`tests/test_live.py` 会检查每条都有音频。
- 敏感词兜底（10-26 加）：DeepSeek 整理出的问题和气氛摘要，含 `work/live/blocklist.json` 任一词（不分大小写）或问题超过 60 字的整条不播，窗口打 `[filter]` 日志。词表用 10-18 那批真实 DeepSeek 输出核对过，没有误伤；注意别加"直播间"这类摘要里常见的词。测试 `python -I tests/test_live.py`。
- 下次真要开播时：先跑一场实测，按真实弹幕节奏回头调 `live_queue.py` 的 COOLDOWN / MAX_AGE、`live_run.py` 的 BATCH_SECONDS（都是拍的）。
- 顺带：`work/speakers/fallback.json` 工作区里那份是 10-16 重跑 `tools/speakers.py` 留下的、与发布配音用的已提交版差 154 行，10-26 已还原成已提交版（10-21 `gsv_ab.py` 盲测读的是那份改过的，不影响"不替换"结论）。

## v1.1.4（2026-10-25 已发布）
- 已发：GitHub Release v1.1.4（latest）= `patches/20261025-2137/` 全部 151 个文件，线上 latest manifest 已核对与本地一致、抽查附件 sha256 一致；插件源码分支 smooth-on-fix 已推到 fork；B 站动态 https://t.bilibili.com/1263372111999664144 + 置顶评论（320645749168）下回复 rpid 321923591664。完整包由用户换到网盘（链接不变）。
- **过场噼啪/电流声**（玩家说"剧情过场有电流声"）：`ra3voice/eaxa.py` 的编码器在每个块开头的 PCM 帧头里写的历史值是 0，自己却按帧内最后两个采样往下编；vgmstream（和游戏）读帧头 → 每块（约 2016 采样 = 0.04 秒）第一段 ADPCM 从错的历史解码，说话时每块一声噼啪，最大约满幅一半。5.1 过场除 LFE 外 5 个声道都被我们重编码，所以背景声道也有。从 v1.0 起的过场全有；剧情对白 / 单位语音是 XAS（`xas.py`），没有这个问题。EA 原版的 PCM 帧头就是帧内最后两个采样，已照此修（两个编码函数），回归测试 `test_eaxa_block_start_has_no_click`（旧测试只看整体信噪比，抓不到）。在真实过场上 vgmstream 解码：sfs01 偏差 >2000 的采样 3044 → 0。
- 排查时走过的弯路（别再走）：试听页放编码前的混音听不出问题——一定要听编码后再解码的声音（`movie.decode` 解 dist 里的 .snd）。匹配 EQ 让过场配音 8～11 kHz 比英文亮（fs 类 33% 超 6 dB）、TTS 停顿里有低频嗡声，都是真的但用户听不出差别，没改。试听页和脚本在 work/qa/{denoise,hffix}、scratchpad。
- 补丁 `patches/20261025-2137/`（version 1.1.4，`--base 20261017-0012 20261013-1101`）：与已发 1.1.2 补丁比只有 4 个 movie 条目不同（其余 272 个逐字节相同），约 1.1 GB。完整包 `release --from-patch 20261025-2137`：release/红警3中文配音MOD_v1.1.4_{完整版,原版,起义时刻}.zip。下一个补丁照样 `--base 20261017-0012 20261013-1101`。
- 完整包里的插件换成 `1.9.5-cnvoice`：1.9.5 + 联机修复 + 1.9.6 测试版的特效计时 / 发光 / 粒子 / 补间修复（cherry-pick 9 个提交，不含曳光弹、阴影、拉近），源码 Documents/RA3Modding/SAGE-smooth 分支 smooth-on-fix 提交 74cc48f（**要推到 fork，来源说明里的链接才有效**），dll sha1 E50AB551…。测试台录像校验过：fix120 录像 120 帧回放到结尾无不同步，日志 logicrate 三处、glow/pfxcull/clock/fxdelays 都生效、无内存重叠。不给作者发新 PR（用户决定）。
- 本机两个游戏已用 1.1.4 完整包（免提权测试版安装器）装好：版本 1.1.4、过场和插件与打包内容逐字节一致。

## v1.1.3（2026-10-24，只有完整包）
- 改动只有高帧率插件和安装器：`third_party/sage-unlocked/CnCFpsUnlocker.dll` 换成我们的修复版（SAGE-Unlocked 分支 fix-logic-rate 的 b3bde98 编出，sha1 B5179A3A…，就是测试台验证过的那个文件），其余插件文件仍是原版 1.9.5。`来源说明.txt` 按 GPL 写明改了什么、修改后源代码地址（ra3cv.py 的 `FPS_SOURCE`）和 PR。安装器诊断：插件既不是包里这份、日志里也没有 `| logicrate ` 时报"可能是旧版"。
- 打包：`ra3cv.py release --from-patch 20261020-2359 --version 1.1.3`（新加的 `--version`）。配音内容、build 20261020-2359、base 20261017-0012 都和 1.1.2 一样，所以不出补丁、GitHub 不用动；下一个补丁照样 `--base 20261017-0012 20261013-1101`。与 1.1.2 包逐文件对比只差：插件 dll、来源说明、package.json 的版本号、安装器、说明.txt。
- "检查更新"送不了插件（补丁只带配音），玩家要重新运行新安装器才会换插件；勾着高帧率点"安装 / 更新"即可，帧率设置保留。已在本机两个游戏上用免提权测试版安装器（`build_installer.py --test`）从 1.1 升级验证：dll 换成修复版、fps=120 保留、旧版警告消失。
- 起义时刻 1.1（Steam）2026-11-01 用户实测：`logicrate` 三处、`newtick 0x632570` 都装上，帝国第一关 120 帧正常。
- **起义时刻隐形单位**（2026-10-31 B 站评论；上游 issue TheeHorse/SAGE-Unlocked#36，报告人的 `ra3ep1_1.0.game` 和 Steam 版代码地址全对不上，是别的发行版本）：插件找不到"新逻辑帧"检查（newtick）时，分批跑逻辑（batches）会让迷雾里造的单位出雾后一直不画、点不中。Steam 版 1.0（0x64B290）、1.1 都找得到。修法 `1.9.5-cnvoice2`（SAGE-smooth smooth-on-fix 8374f48，已推 fork）：装不上 newtick 就自动按 `skip=batches` 跑、日志的 skip 里写出来。用户实测 A/B：旧版 + `skip=newtick` 复现隐形船，cnvoice2 同 ini 日志 `skip=newtick,batches`、船都看得见。**还没进安装包**（third_party 仍是 E50AB551，下次出完整包再换，记得改 FPS_SOURCE 链接）；用户的起义时刻 Data 里现在是 cnvoice2（安装器诊断会报"可能是旧版"，属预期）。#36 下已留言（2026-11-01，改过一次）：报告人自己已查到 0x621AB7 没被认出、要求放宽查找；我们指出那处和 Steam 版的主调度函数（0x6614A6 / 0x648406，前面 `FF D0`、`mov edi,eax; cmp edi,6`）同形，不是检查函数（前面 `CC`、`push esi; mov esi,eax; cmp esi,6`），放宽会把调度函数换掉；请他贴 0x402B50 附近的字节。玩家临时办法：`Data\SAGEUnlocked.ini` 末尾加 `skip=batches`（起义时刻没联机，无副作用）。离线查找工具：scratchpad 里的 Probe.cs 思路是反射调用插件的 FindRenderFps / FindPacingSites / IsPhaseRatioSite / IsCallTarget。
- 用户手动上传 release/红警3中文配音MOD_v1.1.3_{完整版,原版,起义时刻}.zip 到夸克和百度网盘。

## v1.1.2（2026-10-21，补丁）
- `patches/20261020-2359/` 全部 151 个文件 = GitHub Release v1.1.2（latest）。内容：1.1.1 的全部内容 + 原版 257 句联机对齐（核对过：起义时刻部分与 1.1.1 逐字节相同，原版只多这 257 句）。下一个补丁 `--base 20261017-0012 20261013-1101`。
- 完整包 v1.1.2（`ra3cv.py release --from-patch 20261020-2359`，build 20261020-2359、base 仍是 20261017-0012）：release/红警3中文配音MOD_v1.1.2_{完整版,原版,起义时刻}.zip，用户手动上传到夸克和百度网盘（链接不变）。这是第一个带断点续传安装器的完整包。没放 GitHub。

## v1.1.1（2026-10-17 已发布，补丁）
- GitHub Release v1.1.1（latest）= `patches/20261017-0329/` 全部 150 个文件，一份清单两条：build 20261017-0329（base 20261017-0012，1.1 玩家，约 41 MB）和 20261017-0329.20261013-1101（base 1101，老玩家累积约 1 GB）。线上清单已核对；GitHub 下载支持 Range（206）。
- 只发补丁，没出完整包：安装器的断点续传仍要等下一次完整包。
- B 站 BV1tGpr6REsK 编辑后重新提交审核（2026-10-17）：P1 重剪（开场直接库可夫中文，去掉 9 秒无声文字卡；B 站反馈 3 秒跳出率高）、P2 去标题卡且录像里的简报/通话换成 1.1.1 配音（`patch_gameplay_audio.py`，含 afs07 谭雅）、新增 P3「1.1 更新对比」（`docs/article/make_update_video.py`）；简介加了 1.1.1 说明、更新包大小和安装器校验码。经验：开头第一秒就要有人声，说明叠在画面上。下一个补丁照样 `--base 20261017-0012 20261013-1101`。

## 1.1.1 的改动（2026-10-17）
- 多音字筛查：`tools/polyphone_audit.py`（全部台词的多音字 + Whisper 听写对照）→ `tools/polyphone_score.py`（把字换成各读音的同音字，让 Whisper 按声音打分；只比声母韵母，声调分不出；按组校准去掉系统偏差）→ `tools/polyphone_page.py` 试听页。63 句候选里用户确认念错 9 处，加上同词的地名共 18 句重配：戛纳 5、海参崴 7、落空 2、就落那儿、伤得多重、朝步兵、一模一样（三种写法都不行，改说法「本是一体！」，字幕同步）。
- `work/terms/pronounce.json` 支持 `assets`（只对指定台词生效）。经验：IndexTTS2 认带声调拼音（`WEI1`、`ZHONG4`、`CHAO2`、`LUO4` 有效），但「戛纳」「落空」写拼音无效，改同音字（颊、洛空）才对；改完必须听，不能只看打分。
- 旧录音在 `archive/polyphone_redub/`，落选候选在 `archive/choose_rejected/`。与 v1.1 比：单位/任务 7 句、过场 7 个、起义字幕文件有变，其余不变。
- 安装器断点续传（见「发补丁」），未进已发安装包。

## 1.0.2 之后已改（2026-10-16，已随 v1.1 发布）
- 副官补配 5 句（EA 拼错前缀，原来是英文）：Svea_UltraNagnticSatellteReady「终极磁力卫星准备完毕！」（界面名也由“超磁力卫星”改为“终极磁力卫星”）、Svea_MagnticSingularityReady、Svea_ / Ivea_RedAlertAct、Ieve_SecurityPointGranted。全量英文排查（tools/english_audit.py，work/english_audit/）只找到这些；其余是 Whisper 幻觉、惨叫、背景广播和 TEMP_ 占位。
- 「弹」读音：work/terms/pronounce.json，配音时 弹→蛋（弹性/动弹除外），字幕不变；23 句高风险（中弹/装弹/补弹/一弹/弹舱…）已重配，单位里普通“炸弹/导弹”没重配。
- 过场参考音改为从实测开口截取（clean_refs.py）；545 句（被前一人声音污染的 414 + speakers.py 新查出的）重配，keep_better 择优：395 句换新（86 句旧版音高明显不对）、150 句留旧。串人确认的 4 句（达莎、宾汉姆、切尔登科、库可夫）已修。
- 复查（2026-10-16 晚）：tools/check_refs.py 用 Whisper 核对新参考音是否真是这句台词，15 段截错（电话铃、别的台词）→ 记入 work/speakers/bad_onset_refs.json（clean_refs 对它们改回按字幕截），其中已换新的 6 句退回旧版；换新后多了停顿/拖长且旧版音高正常的 5 句也退回。最终过场换新 389 句。jfs07_02「谢谢，父亲」原为女声，ref_override→R_jfs07_31 重配为男声。仍拿不准 4 句（work/voice_audit/doubtful.json）列在试听页最后，等用户听。新旧音色明亮度中位比 1.00、响度差 +0.1 dB，无系统偏移。
- 全量过场声纹检测（2026-10-16 夜）：check_refs 核实全部 2782 段参考音（2723 段含本句台词，work/voice_audit/ref_text_all.csv）；voice_audit 只用核实过的参考比对，pYIN 复测音高后，训练关等大部分「男女颠倒」是音高测量误差（声纹相似 0.6–0.83）。fix_swaps.py 对 4 句借同一演员参考重配，均未更像本人，已全部退回（配置也撤回）。拿不准的 11 句列在试听页最后（work/voice_audit/doubtful.json），只能人耳判断。mission 批次已支持 ref_override（work/speakers/ref_override_mission.json，目前为空）。
- 用户试听（2026-10-17）：11 句拿不准的里，U_chwinfs_23「(Ah, hell...)」原声无人声→不配音（voices 移到 archive/silent_lines，字幕保留）；U_ath02kj02_03、R_sfs00_26、U_ch12mv02_01 语气不对→ choose_takes.py 出三个候选，用户都选 A；其余 7 句没问题。与 v1.0.2 比：原版 73 / 起义 23 个过场有变，正好是含改动句子的那些。
- fx.py：P0 改为原样复制；voices/movie 已按 archive/voices_movie_0430 还原并同步 clean（之前 fix14 留下的不一致曾让 fx 回退已发布台词）。
- 验证：重建后与 v1.0.2 比，原版 74 / 起义 21 个过场有变，正好是含换新句子的那些；语音包只重编码改动的句子。试听：work/review/index.html（tools/review_page.py）。
- 发布前要定：这些改动的过场补丁仍约数百 MB（补丁累积 + 旧安装器不复用下载），建议和“安装器按校验值复用下载”一起出完整包。

## v1.0.2（2026-10-16 已发布）
- GitHub Release v1.0.2 = `patches/20261016-0023/` 全部 136 个文件；base 仍是 20261013-1101，所以下一个补丁照样 `--base 20261013-1101`。只发了补丁，没有新完整包（新玩家装 1.0.1 完整包后检查更新）；安装器修复（151eb34）和试听索引的偏移仍要等下一次完整包。
- 内容：1054 句过场按演员开口对齐（work/movie_offsets.json，字幕保持原版时间）、谭雅 R_afs07_08 重配、停顿处漏掉的英文、被压太小声的中文。
- B 站：动态 https://t.bilibili.com/1259701847713644552 + 置顶评论（rpid 320645749168）下回复。内置浏览器的 B 站登录会丢（蓝屏后要用户重新扫码）。
- 感情试点（work/pilot/afs07，tools/pilot_emotion.py）：A/B/C 用户盲听都不理想（还原度、连续性、口型）。根因：过场参考音是从混音里分离的、逐句独立生成、中文比英文长。待用户在「暂停 / 针对根因再试 / 先调研新模型」中选。

## 过场配音对齐演员开口（2026-10-15/16，已完成）
- 已证实：全屏过场（afs/sfs/jfs、mm 简报）原版字幕普遍比演员开口早 1.2–1.7 秒（A01MM01 画面：字幕 2.3 s 时 Krukov 还在走进画面，3.6 s 开口），通话小窗（th）晚约 0.7 秒。中文过去按字幕时间放 → 比口型早。决定：中文对齐演员开口，字幕保持原版时间。
- 工具 `tools/align_movies.py`：`transcribe`（Whisper 逐词时间戳，限流，可续跑，按静音切 ≤25 s 段、max_new_tokens 200、显存不够自动对半切）→ `work/align/<游戏>/<过场>.json`；`offsets` → `work/align/report.csv` + `work/align/offsets.json`（提议值；规则：第一个词「结束点」附近最后开始的人声段为开口，|偏移|≥0.35 s 才挪，邻句一致时补上没认出的句子）。试跑的 7 个过场和手工测的 4 句全部吻合。
- 进度：831 个过场里转写完 632 个，接着跑 `python -I -X utf8 tools/align_movies.py transcribe`（已完成的自动跳过）。
- 下一步：`offsets` → 看分布和异常值 → 把 offsets.json 合进 `work/movie_offsets.json` → `ra3cv.py build`（只重编码受影响的过场）→ 用 scratchpad 的 leftover_en / quiet_dub 检测复查 → 打包工具两处隐患（见上）→ 1.0.2。之后：编码器按声道并行。

## 构建缓存（2026-10-14 改）
- 语音包按句缓存在 `work/voice_cache/<游戏>/`（键 = wav 内容 + 原版音频 + 资源格式 + 编码代码），没命中的句子 7 进程并行编码。
- 过场缓存（`work/movie_cache/`）的键是「准备阶段的结果」（每句的位置、速度、音量后的整条配音轨 + 英文去除范围）+ 混音编码代码，不再是 movie.py 全文：改放置/音量算法时只有结果真变了的过场才重编码。改 `movie.mix` 及其调用的函数、eaxa.py、vgm.py 会让全部过场重编码（这是对的）。
- 实测：什么都没变 1 分 41 秒；只动一个过场约 5 分钟（长过场的 Python EA-XA 编码本身要 4 分钟）；首次/编码代码变了约 12 分钟（以前 110 分钟）。
- `ra3cv.py build --movies afs07 a07th08`：只重建这些过场到现有 dist，其余直接取缓存，build.json 标 partial；release 和 patch 会拒绝 partial 或 test 构建，发版前跑一次完整 `build`。

## 战役扩展与测试台（已迁出）
- 新战役 / 新地图 / 新单位 / 引擎工具链 / 测试台已拆到独立仓库 RA3-CampaignLab（`..\RA3-CampaignLab`，https://github.com/77652189/RA3-CampaignLab），交接见那边的 HANDOFF.md 与 docs/plan.md。

## 改一句台词的流程
1. 改 `lines/<mission|movie|...>_zh_*.json` 里对应 asset 的 zh → `python -I -X utf8 tools/merge_zh.py <批次>`
2. 删掉 `candidates/<批次>/<asset>_*.wav` → `third_party/index-tts/.venv/Scripts/python.exe -I -X utf8 tools/dub.py <批次> --takes 10 --only <asset>`
3. `python -I -X utf8 tools/pick.py <批次>` → `.venv python tools/fx.py apply <批次>`
4. `python -I -X utf8 ra3cv.py build` → `tests/test_pipeline.py` → `ra3cv.py release` → `ra3cv.py install --components all`
   （只改了界面文字/术语时，可只重建文字组件：`ra3cv.build_text`）

- **别整批重跑 pick.py 就直接发补丁**：pick 的打分含停顿检测，那段代码在部分批次最后一次 pick 之后改过，整批重跑会给已发布的台词换候选（2026-10-13 帝国 12 句）并让同组整条 EQ 曲线跟着变。重跑后用 `python -I -X utf8 tools/restore_from_install.py <批次…> --keep <这次要改的 asset…>` 从游戏里装着的正式版把其余台词还原回 voices/ 和 clean/，再 build、patch。还原后会剩几十句采样级（-75 dB）差异，可忽略。
- 坠机（VoiCrash）、坠落（VoiFal）、惊吓（VoiFear）是有台词的喊话，2026-10-13 起配音；阵亡（Die）仍保留原声（tools/nonverbal_probe.py 用 Whisper 核过）。pick 设计同组 EQ 时不计这几类，免得带偏整组。

## 发补丁（在线更新）
- 仓库：https://github.com/77652189/RA3-ChineseVoice（公开，只放代码；提交用 noreply 邮箱）。
  发 v1.0 时同时建一个 Release，附件里放 `{"patches": [], "mirrors": []}` 的 manifest.json，否则“检查更新”会报 404。
- 前提：正式版 `ra3cv.py release` 时 `UPDATE_URL`（环境变量 `CNVOICE_UPDATE_URL`）已指向
  `https://github.com/<owner>/<repo>/releases/latest/download/manifest.json`，且留着 `releases/<build>.json`。
- 改完台词照上面 1–3 步、`ra3cv.py build` 后：`python -I -X utf8 ra3cv.py patch --base <玩家可能装着的每个正式版 build，新的在前> --version 1.x --notes "改了什么"`
- 把 `patches/<新 build>/` 里**所有文件**（扁平命名，含 manifest.json）作为一个新的 GitHub Release 附件上传，标为 latest。
  补丁对各自的 base 累积，manifest 每个 base 只放最新一条；安装器装新补丁前会先清掉旧补丁。
- 备用下载地址（加速前缀）写在 `UPDATE_MIRRORS`，会随 manifest 下发。
- 本地验证：`scratchpad/guitest/update_test.py`（假服务器 + 假游戏目录，含直连失败走备用地址、旧补丁清理）。
- 断点续传（2026-10-17，**还没进已发的安装包**，随下一次完整包发出）：下载中断留下的 `.part` 下次用 Range 接着下（服务器回 200 就从头下，续传位置不对就报错重试，校验失败删掉重下）。验证：`scratchpad/guitest/resume_test.py <exe>`（第一次下到 40% 断开）；多 base 清单：`multibase_test.py <exe>`。

## 硬约束（原文）
- 停任务只能按 PID 或完整命令行：先停 pipeline，再停 dub 子进程，删掉写了一半的 wav。
- 长时间显卡任务开跑前先问用户要不要限流。
- 不改游戏原文件，只用安装器的方式：备份后插入 SkuDef。不提交 git，不对外发布。下载任何东西都要用户明确同意。
- heredoc 里的反斜杠会被吃掉：带 `\` 的路径用 `chr(92)`，或者直接用 Edit 工具改。
- 字幕和界面文字以配音为准，不为对齐官方字幕去重配。
