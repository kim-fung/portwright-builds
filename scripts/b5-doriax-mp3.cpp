#include <cstdio>
#include <vector>
#include "dr_mp3.h"
int main(int argc, char** argv) {
    FILE* f = fopen(argv[1], "rb"); std::vector<char> data; char buffer[65536]; size_t n;
    while ((n = fread(buffer, 1, sizeof buffer, f)) > 0) data.insert(data.end(), buffer, buffer + n);
    fclose(f);
    drmp3_config config; drmp3_uint64 frames = 0;
    float* samples = drmp3_open_memory_and_read_pcm_frames_f32(data.data(), data.size(), &config, &frames, nullptr);
    if (!samples || !frames) return 1;
    f = fopen(argv[2], "wb"); fwrite(samples, sizeof(float) * config.channels, (size_t)frames, f); fclose(f);
    printf("%s: %u channels, %u Hz, %llu frames\n", argv[2], config.channels, config.sampleRate, (unsigned long long)frames);
}
