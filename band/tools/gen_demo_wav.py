import struct, math, wave, array

SR = 8000
DUR = 8.0
N = int(SR * DUR)

# 一段简单的调式音阶（A minor pentatonic），用作开箱自检音
# 每个音 0.6s，最后一个音拉长收尾
notes = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0, 783.99, 659.25]
samples = array.array('h', [0]) * N
i = 0
for f in notes:
    n = int(SR * 0.6)
    for k in range(n):
        if i >= N: break
        t = k / SR
        # 包络：快速起音 + 缓慢衰减，避免爆音
        env = min(1.0, t * 30) * math.exp(-t * 2.2)
        v = (math.sin(2 * math.pi * f * t) * 0.62
             + math.sin(4 * math.pi * f * t) * 0.12) * env * 0.5
        samples[i] = int(max(-1, min(1, v)) * 32767)
        i += 1
# 收尾静音，方便听到播放结束
for k in range(i, N):
    samples[k] = 0

with wave.open('band/src/common/music/demo.wav', 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(samples.tobytes())
print('demo.wav: 8s, 8000Hz mono 16-bit PCM')
