#include <Arduino.h>
#include <Adafruit_NeoPixel.h>

constexpr uint8_t LED_PIN = 18;
constexpr uint16_t LED_COUNT = 144;

Adafruit_NeoPixel strip(
    LED_COUNT,
    LED_PIN,
    NEO_GRB + NEO_KHZ800
);

void setup() {
    Serial.begin(115200);

    strip.begin();
    strip.clear();
    strip.show();

    Serial.println("Project Starsea - First Light");
}

void loop() {
    static int head = 0;

    constexpr int TAIL_LENGTH = 24;
    constexpr int FRAME_DELAY = 40;

    strip.clear();

    for (int j = 0; j < TAIL_LENGTH; j++) {
        int index =
            (head - j + LED_COUNT) % LED_COUNT;

        float t = (float)j / (TAIL_LENGTH - 1);

        // 拖尾亮度逐渐衰减
        float fade = (1.0f - t) * (1.0f - t);

        // 青绿 -> 蓝 -> 紫
        float r = 20.0f * t;
        float g = 24.0f * (1.0f - t);
        float b = 16.0f + 16.0f * t;

        strip.setPixelColor(
            index,
            strip.Color(
                (uint8_t)(r * fade),
                (uint8_t)(g * fade),
                (uint8_t)(b * fade)
            )
        );
    }

    strip.show();

    head = (head + 1) % LED_COUNT;

    delay(FRAME_DELAY);
}