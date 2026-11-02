"""说话头像试验：把 API 格式 workflow 投给本地 ComfyUI，记耗时和显存峰值，出 288x288 / 24 fps 的成片。

先启动 ComfyUI（third_party/comfyui，`python main.py --listen 127.0.0.1`），再：
    python -X utf8 tools/cutscene_probe.py infinitetalk [clip ...]
产出在 work/cutscene_probe/video/<model>_<clip>.mp4 和 results.json（试听页读它）。
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMFY = os.path.join(ROOT, 'third_party', 'comfyui')
PROBE = os.path.join(ROOT, 'work', 'cutscene_probe')
FF = os.path.join(ROOT, 'third_party', 'ffmpeg', 'ffmpeg.exe')
URL = 'http://127.0.0.1:8188'
CLIPS = ['zh_CNV_A4_004', 'zh_CNV_A4_050', 'en_CNV_A4_050', 'en_CNV_A4_021']
PORTRAIT = os.path.join(PROBE, 'portrait', 'voss', 'p1.png')
PROMPT_TEXT = ('a woman commander is speaking calmly to the camera, natural lip movement, '
               'subtle head movement, steady camera, indoor command room')
NEG_TEXT = ('bright tones, overexposed, static, blurred details, subtitles, worst quality, low quality, '
            'JPEG compression residue, ugly, deformed, disfigured, extra fingers, still picture, messy background')


def _post(path, obj):
    req = urllib.request.Request(URL + path, json.dumps(obj).encode(), {'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:  # ComfyUI 把校验错误放在响应体里
        raise RuntimeError(e.read().decode('utf8', 'replace')) from None


def _get(path):
    return json.load(urllib.request.urlopen(URL + path))


class VramPoll(threading.Thread):
    """nvidia-smi 轮询整卡已用显存（Windows 下取不到分进程数据，含桌面约 2 GB 底噪）。"""
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.peak = 0
        self.base = self.read()
        self.ram_total, self.ram_min_free = self.ram()

    @staticmethod
    def ram():
        """(系统内存总量, 当前可用) MiB。"""
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [('l', ctypes.c_ulong), ('load', ctypes.c_ulong), ('tp', ctypes.c_ulonglong), ('ap', ctypes.c_ulonglong),
                        ('tpf', ctypes.c_ulonglong), ('apf', ctypes.c_ulonglong), ('tv', ctypes.c_ulonglong), ('av', ctypes.c_ulonglong),
                        ('ae', ctypes.c_ulonglong)]
        m = MS()
        m.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.tp // 2**20, m.ap // 2**20

    @staticmethod
    def read():
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True).stdout.strip().splitlines()[0]
        return int(out)

    def run(self):
        while not self.stop:
            self.peak = max(self.peak, self.read())
            self.ram_min_free = min(self.ram_min_free, self.ram()[1])
            time.sleep(0.5)


def run_prompt(prompt, timeout=3600):
    """投一个 workflow，等完成。返回 (耗时秒, 显存峰值 MiB, 底噪 MiB, history 条目)。"""
    poll = VramPoll()
    poll.start()
    t0 = time.time()
    pid = _post('/prompt', {'prompt': prompt})['prompt_id']
    while True:
        h = _get('/history/' + pid)
        if pid in h and h[pid].get('status', {}).get('completed') is not None:
            break
        if time.time() - t0 > timeout:
            poll.stop = True
            raise TimeoutError('超时')
        time.sleep(2)
    secs = time.time() - t0
    poll.stop = True
    entry = h[pid]
    if entry['status'].get('status_str') != 'success':
        raise RuntimeError(json.dumps(entry['status'], ensure_ascii=False)[:3000])
    run_prompt.ram_used_peak_mib = poll.ram_total - poll.ram_min_free   # 系统内存峰值（含其他进程）
    run_prompt.ram_total_mib = poll.ram_total
    return secs, poll.peak, poll.base, entry


def find_output(entry):
    for node in entry['outputs'].values():
        for key in ('gifs', 'images', 'videos'):
            for f in node.get(key, []):
                p = os.path.join(COMFY, 'output', f.get('subfolder', ''), f['filename'])
                if f['filename'].endswith('.mp4') and os.path.exists(p):
                    return p
    raise FileNotFoundError('workflow 没产出 mp4')


def finalize(src, dst, size=288, fps=24, seconds=None):
    """缩到 size x size、24 fps，保留音频；seconds 给定时截到这个长度（小窗片长要等于音频）。"""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    cut = ['-t', f'{seconds:.3f}'] if seconds else []
    subprocess.run([FF, '-y', '-v', 'error', '-i', src, '-vf', f'scale={size}:{size}:flags=lanczos,fps={fps}'] + cut +
                   ['-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', dst],
                   check=True)


def stage_inputs(clips):
    d = os.path.join(COMFY, 'input')
    shutil.copy(PORTRAIT, os.path.join(d, 'voss_p1.png'))
    for c in clips:
        shutil.copy(os.path.join(PROBE, 'audio', c + '.wav'), os.path.join(d, c + '.wav'))


# ---------- InfiniteTalk（Kijai WanVideoWrapper，GGUF Q4_K_M，块交换）----------
def infinitetalk_prompt(clip, side=480, seed=2, steps=6):
    return {
        '1': {'class_type': 'WanVideoVAELoader', 'inputs': {'model_name': 'wanvideo\\Wan2_1_VAE_bf16.safetensors', 'precision': 'bf16'}},
        '2': {'class_type': 'WanVideoBlockSwap', 'inputs': {'blocks_to_swap': 20, 'offload_img_emb': False, 'offload_txt_emb': False}},
        '3': {'class_type': 'WanVideoLoraSelect', 'inputs': {
            'lora': 'WanVideo\\lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors', 'strength': 1.0,
            'low_mem_load': False, 'merge_loras': False}},  # GGUF 不能合并 LoRA
        '4': {'class_type': 'MultiTalkModelLoader', 'inputs': {'model': 'WanVideo\\Wan2_1-InfiniteTalk_Single_Q4_K_M.gguf'}},
        '5': {'class_type': 'WanVideoModelLoader', 'inputs': {
            'model': 'WanVideo\\wan2.1-i2v-14b-480p-Q4_K_M.gguf', 'base_precision': 'fp16_fast', 'quantization': 'disabled',
            'load_device': 'offload_device', 'attention_mode': 'sdpa', 'block_swap_args': ['2', 0],
            'lora': ['3', 0], 'multitalk_model': ['4', 0]}},
        '6': {'class_type': 'CLIPVisionLoader', 'inputs': {'clip_name': 'clip_vision_h.safetensors'}},
        '7': {'class_type': 'LoadImage', 'inputs': {'image': 'voss_p1.png'}},
        '8': {'class_type': 'ImageScale', 'inputs': {'image': ['7', 0], 'upscale_method': 'lanczos', 'width': side,
                                                     'height': side, 'crop': 'center'}},
        '9': {'class_type': 'WanVideoClipVisionEncode', 'inputs': {
            'clip_vision': ['6', 0], 'image_1': ['8', 0], 'strength_1': 1.0, 'strength_2': 1.0, 'crop': 'center',
            'combine_embeds': 'average', 'force_offload': True}},
        '10': {'class_type': 'WanVideoTextEncodeCached', 'inputs': {
            'model_name': 'umt5-xxl-enc-fp8_e4m3fn.safetensors', 'precision': 'bf16', 'positive_prompt': PROMPT_TEXT,
            'negative_prompt': NEG_TEXT, 'quantization': 'disabled', 'use_disk_cache': False, 'device': 'gpu'}},
        '11': {'class_type': 'Wav2VecModelLoader', 'inputs': {
            'model': 'wav2vec2-chinese-base_fp16.safetensors', 'base_precision': 'fp16', 'load_device': 'main_device'}},
        '12': {'class_type': 'LoadAudio', 'inputs': {'audio': clip + '.wav'}},
        '13': {'class_type': 'MultiTalkWav2VecEmbeds', 'inputs': {
            'wav2vec_model': ['11', 0], 'audio_1': ['12', 0], 'normalize_loudness': True, 'num_frames': 400, 'fps': 25.0,
            'audio_scale': 1.0, 'audio_cfg_scale': 1.0, 'multi_audio_type': 'para'}},
        '14': {'class_type': 'WanVideoImageToVideoMultiTalk', 'inputs': {
            'vae': ['1', 0], 'width': side, 'height': side, 'frame_window_size': 81, 'motion_frame': 9,
            'force_offload': False, 'colormatch': 'disabled', 'start_image': ['8', 0], 'tiled_vae': False,
            'clip_embeds': ['9', 0], 'mode': 'infinitetalk', 'output_path': ''}},
        '15': {'class_type': 'WanVideoSampler', 'inputs': {
            'model': ['5', 0], 'image_embeds': ['14', 0], 'steps': steps, 'cfg': 1.0, 'shift': 11.0, 'seed': seed,
            'force_offload': True, 'scheduler': 'dpm++_sde', 'riflex_freq_index': 0, 'text_embeds': ['10', 0],
            'multitalk_embeds': ['13', 0], 'denoise_strength': 1.0, 'batched_cfg': False, 'rope_function': 'comfy',
            'start_step': 0, 'end_step': -1, 'add_noise_to_samples': True}},
        '16': {'class_type': 'WanVideoPassImagesFromSamples', 'inputs': {'samples': ['15', 0]}},
        '17': {'class_type': 'VHS_VideoCombine', 'inputs': {
            'images': ['16', 0], 'audio': ['12', 0], 'frame_rate': 25.0, 'loop_count': 0,
            'filename_prefix': 'probe/infinitetalk_' + clip, 'format': 'video/h264-mp4', 'pingpong': False,
            'save_output': True, 'pix_fmt': 'yuv420p', 'crf': 14, 'save_metadata': False, 'trim_to_audio': False}},
    }


# ---------- EchoMimicV3 Flash（smthemex/ComfyUI_EchoMimic，1.3B）----------
def echomimic_prompt(clip, side=512, seed=2, steps=8, fps=25):
    return {
        '1': {'class_type': 'Echo_LoadModel', 'inputs': {
            'vae': 'Wan2.1_VAE.pth', 'lora': 'None', 'denoising': True, 'infer_mode': 'audio_drived',
            'lowvram': False, 'teacache_offload': True, 'block_offload': True, 'use_mmgp': 'None',
            'version': 'V3_flash'}},
        '2': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': 'umt5_xxl_fp8_e4m3fn_scaled.safetensors',
                                                      'type': 'wan', 'device': 'default'}},
        '3': {'class_type': 'CLIPVisionLoader', 'inputs': {'clip_name': 'clip_vision_h.safetensors'}},
        '4': {'class_type': 'LoadImage', 'inputs': {'image': 'voss_p1.png'}},
        '5': {'class_type': 'LoadAudio', 'inputs': {'audio': clip + '.wav'}},
        '6': {'class_type': 'Echo_Predata', 'inputs': {
            'info': ['1', 1], 'image': ['4', 0], 'audio': ['5', 0], 'prompt': PROMPT_TEXT, 'negative_prompt': NEG_TEXT,
            'pose_dir': 'pose_01', 'width': side, 'height': side, 'fps': float(fps), 'facemask_ratio': 0.1,
            'facecrop_ratio': 0.8, 'length': 138, 'partial_video_length': 97, 'draw_mouse': False,
            'motion_sync_': False, 'clip': ['2', 0], 'clip_vision': ['3', 0]}},
        '7': {'class_type': 'Echo_Sampler', 'inputs': {
            'model': ['1', 0], 'emb': ['6', 0], 'seed': seed, 'cfg': 6.0, 'steps': steps, 'sample_rate': 16000,
            'context_frames': 12, 'context_overlap': 3, 'save_video': False}},
        '8': {'class_type': 'CreateVideo', 'inputs': {'images': ['7', 0], 'fps': float(fps), 'audio': ['5', 0]}},
        '9': {'class_type': 'SaveVideo', 'inputs': {'video': ['8', 0], 'filename_prefix': 'probe/echomimic_' + clip,
                                                    'format': 'auto', 'codec': 'auto'}},
    }


# ---------- MiniMax H3（ComfyUI 原生节点，blueprints/Image to Video (MiniMax H3).json；纯文字生成，开 turbo 8 步 LoRA）----------
H3_PROMPT = ('Cinematic establishing shot of the Sapporo Snow Festival grounds at dusk: enormous detailed ice and snow '
             'sculptures lit by colored lights, a wide avenue lined with festival stalls, crowds of tourists in winter coats '
             'clapping, an Allied military convoy of armored trucks rolling slowly down the avenue, light snowfall. '
             'The camera glides forward at street level. Retro-futuristic alternate-history 1980s look, saturated colors. '
             'No text, no subtitles.')


def h3_prompt(seed=2, width=1344, height=768, length=124, steps=8, prompt=H3_PROMPT,
              unet='minimax_h3_fl2va_pruned_w6a8.safetensors', tag='a4_snow_festival'):
    return {
        '1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': unet, 'weight_dtype': 'default'}},
        '2': {'class_type': 'LoraLoaderModelOnly', 'inputs': {
            'model': ['1', 0], 'lora_name': 'minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors', 'strength_model': 1.0}},
        '3': {'class_type': 'CLIPLoader', 'inputs': {
            'clip_name': 'qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors', 'type': 'minimax', 'device': 'default'}},
        '4': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'minimax_h3_video_vae_fp16.safetensors'}},
        '5': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'minimax_h3_audio_vae_fp32.safetensors'}},
        '6': {'class_type': 'MiniMaxH3ImageToVideo', 'inputs': {
            'clip': ['3', 0], 'vae': ['4', 0], 'prompt': prompt, 'width': width, 'height': height, 'length': length}},
        '7': {'class_type': 'RandomNoise', 'inputs': {'noise_seed': seed}},
        '8': {'class_type': 'KSamplerSelect', 'inputs': {'sampler_name': 'res_multistep'}},
        '9': {'class_type': 'BasicScheduler', 'inputs': {'model': ['2', 0], 'scheduler': 'simple', 'steps': steps, 'denoise': 1.0}},
        '10': {'class_type': 'BasicGuider', 'inputs': {'model': ['2', 0], 'conditioning': ['6', 0]}},
        '11': {'class_type': 'SamplerCustomAdvanced', 'inputs': {
            'noise': ['7', 0], 'guider': ['10', 0], 'sampler': ['8', 0], 'sigmas': ['9', 0], 'latent_image': ['6', 1]}},
        '12': {'class_type': 'VAEDecode', 'inputs': {'samples': ['11', 0], 'vae': ['4', 0]}},
        '13': {'class_type': 'VAEDecodeAudio', 'inputs': {'samples': ['11', 0], 'vae': ['5', 0]}},
        '14': {'class_type': 'CreateVideo', 'inputs': {'images': ['12', 0], 'audio': ['13', 0], 'fps': 24.0}},
        '15': {'class_type': 'SaveVideo', 'inputs': {'video': ['14', 0], 'filename_prefix': 'probe/h3_' + tag,
                                                     'format': 'auto', 'codec': 'auto'}},
    }


def sampling_seconds_per_step(steps):
    """从 ComfyUI 日志最后一条进度条读平均每步秒数。"""
    import re
    try:
        tail = open(os.path.join(ROOT, 'work', 'logs', 'comfy.log'), encoding='utf8', errors='replace').read()[-6000:]
    except OSError:
        return None
    hit = re.findall(rf'{steps}/{steps} \[(\d+):(\d+)(?::(\d+))?<', tail.replace(chr(13), chr(10)))
    if not hit:
        return None
    parts = [int(x) for x in hit[-1] if x != '']
    secs = parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]
    return round(secs / steps, 1)


def main_h3():
    """h3 <tag> <unet 文件名> <宽> <高> <帧数> [<步数>]：A4 雪祭会场。超过 1 小时就中断（总控定的停止线）。"""
    tag, unet, w, h, n = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
    steps = int(sys.argv[7]) if len(sys.argv) > 7 else 8
    rpath = os.path.join(PROBE, 'results.json')
    results = json.load(open(rpath, encoding='utf8')) if os.path.exists(rpath) else {}
    key = 'h3/' + tag
    try:
        secs, peak, base, entry = run_prompt(h3_prompt(width=w, height=h, length=n, steps=steps, unet=unet, tag=tag), timeout=3600)
    except Exception as e:  # noqa: BLE001
        try:
            _post('/interrupt', {})
        except Exception:  # noqa: BLE001
            pass
        results[key] = {'ok': False, 'error': str(e)[:3000], 'unet': unet, 'size': f'{w}x{h}x{n}'}
        print('FAILED', str(e)[:2000], flush=True)
    else:
        dst = os.path.join(PROBE, 'video', f'h3_{tag}.mp4')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(find_output(entry), dst)
        results[key] = {'ok': True, 'seconds': round(secs, 1), 'vram_peak_mib': peak, 'vram_base_mib': base,
                        'ram_used_peak_mib': run_prompt.ram_used_peak_mib, 'ram_total_mib': run_prompt.ram_total_mib,
                        'sec_per_step': sampling_seconds_per_step(steps), 'unet': unet, 'size': f'{w}x{h}x{n}',
                        'file': f'video/h3_{tag}.mp4'}
        print(results[key], flush=True)
    json.dump(results, open(rpath, 'w', encoding='utf8'), ensure_ascii=False, indent=1)


BUILDERS = {'infinitetalk': infinitetalk_prompt, 'echomimic': echomimic_prompt}


def wav_seconds(path):
    import wave
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def main_campaign():
    """campaign <lang> <level> <id> ...：给战役台词逐句出说话头像，work/campaign/<lang>/<level>/video/CNV_<id>.mp4。"""
    lang, level, ids = sys.argv[2], sys.argv[3], sys.argv[4:]
    shutil.copy(PORTRAIT, os.path.join(COMFY, 'input', 'voss_p1.png'))
    out_dir = os.path.join(ROOT, 'work', 'campaign', lang, level, 'video')
    rpath = os.path.join(out_dir, 'results.json')
    os.makedirs(out_dir, exist_ok=True)
    results = json.load(open(rpath, encoding='utf8')) if os.path.exists(rpath) else {}
    for i, lid in enumerate(ids):
        ev = 'CNV_' + lid
        dst = os.path.join(out_dir, ev + '.mp4')
        src_wav = os.path.join(ROOT, 'work', 'campaign', lang, level, ev + '.wav')
        if os.path.exists(dst) and results.get(ev, {}).get('ok'):
            print('skip', ev, flush=True)
            continue
        name = f'{lang}_{ev}'
        shutil.copy(src_wav, os.path.join(COMFY, 'input', name + '.wav'))
        print('==', lang, ev, flush=True)
        try:
            secs, peak, base, entry = run_prompt(infinitetalk_prompt(name))
        except Exception as e:  # noqa: BLE001
            results[ev] = {'ok': False, 'error': str(e)[:3000]}
            json.dump(results, open(rpath, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
            print('FAILED', str(e)[:1500], flush=True)
            break
        finalize(find_output(entry), dst, seconds=wav_seconds(src_wav))
        results[ev] = {'ok': True, 'seconds': round(secs, 1), 'vram_peak_mib': peak, 'audio_seconds': round(wav_seconds(src_wav), 2)}
        json.dump(results, open(rpath, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
        print(results[ev], flush=True)


def main():
    if sys.argv[1] == 'campaign':
        return main_campaign()
    if sys.argv[1] == 'h3':
        return main_h3()
    model = sys.argv[1]
    clips = sys.argv[2:] or CLIPS
    stage_inputs(clips)
    rpath = os.path.join(PROBE, 'results.json')
    results = json.load(open(rpath, encoding='utf8')) if os.path.exists(rpath) else {}
    for i, c in enumerate(clips):
        key = f'{model}/{c}'
        print('==', key, flush=True)
        try:
            secs, peak, base, entry = run_prompt(BUILDERS[model](c))
        except Exception as e:  # noqa: BLE001 — 记下失败原因，继续报告
            results[key] = {'ok': False, 'error': str(e)[:3000]}
            print('FAILED', str(e)[:1500], flush=True)
            json.dump(results, open(rpath, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
            break
        dst = os.path.join(PROBE, 'video', f'{model}_{c}.mp4')
        finalize(find_output(entry), dst)
        results[key] = {'ok': True, 'seconds': round(secs, 1), 'vram_peak_mib': peak, 'vram_base_mib': base,
                        'cold_start': i == 0, 'file': os.path.relpath(dst, PROBE).replace('\\', '/')}
        print(results[key], flush=True)
        json.dump(results, open(rpath, 'w', encoding='utf8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
