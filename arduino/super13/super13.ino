// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
//
// Shows what Super13 sends on a color screen shield, on an Arduino Uno.
// Needs the MCUFRIEND_kbv and Adafruit GFX libraries.
//
// It only knows how to draw blocks of pixels, so new screens in Super13 don't
// need a new version of this. Over USB serial, at 1000000 baud:
//
//   On starting, the Uno says "S13 <version> <width> <height> <buffer>\n".
//   The computer sends blocks:
//     'B'  x y w h      two bytes each, high byte first
//     pixels            left to right, top to bottom, as below, until it's full
//     a b               checksum of everything since the 'B'
//   The Uno answers '.' for every 64 bytes it has used, so that the computer
//   never has more than <buffer> bytes on the way, and 'K' after each block.
//   'E' means that something went wrong: reset the Uno and start again.
//
// Pixels are 16-bit colors, packed a little like the QOI image format:
//   00nnnnnn   the last color again, n + 1 times. n = 62: 63 + the next byte
//              times. n = 63: the next two bytes + 1 times.
//   01iiiiii   a color seen before: number i in `seen`
//   10rrggbb   the last color with each part changed by -2 to 1
//   11nnnnnn   n + 1 new colors follow, two bytes each, high byte first
// Each block starts with black as the last color, and `seen` all black.

#include <Adafruit_GFX.h>
#include <MCUFRIEND_kbv.h>

#if !defined(__AVR_ATmega328P__)
#error "This is for an Arduino Uno: it uses the shield's pins directly."
#endif

const uint8_t VERSION = 1;
const uint16_t BUFFER = 1024;           // a power of two
const uint8_t ACK_EVERY = 64;
const uint16_t TOO_LONG = 1000;         // milliseconds to wait in a block

MCUFRIEND_kbv tft;

// ------------------------------------------------------------- receiving

static uint8_t buffer[BUFFER];
static volatile uint16_t filled = 0;    // where the next byte goes
static volatile bool lost = false;
static uint16_t used = 0, ready = 0;    // where the next one is, and the last known `filled`
static uint8_t unanswered = 0, sumA, sumB;
static bool failed = false;

ISR(USART_RX_vect) {
  if (UCSR0A & (_BV(DOR0) | _BV(FE0))) lost = true;
  uint16_t at = filled;
  buffer[at] = UDR0;
  filled = (at + 1) & (BUFFER - 1);
}

static void say(uint8_t c) {
  while (!(UCSR0A & _BV(UDRE0))) {}
  UDR0 = c;
}

static bool arrived() {
  uint8_t s = SREG;
  cli();
  ready = filled;
  SREG = s;
  return ready != used;
}

static void await() {
  uint32_t since = millis();
  while (!arrived())
    if (millis() - since > TOO_LONG) { failed = true; return; }
}

static inline uint8_t take() {
  if (used == ready) {
    if (!failed) await();
    if (failed) return 0;
  }
  uint8_t b = buffer[used];
  used = (used + 1) & (BUFFER - 1);
  sumA += b;
  sumB += sumA;
  if (++unanswered == ACK_EVERY) { unanswered = 0; say('.'); }
  return b;
}

static uint16_t take16() {
  uint8_t high = take();
  return (uint16_t)high << 8 | take();
}

// --------------------------------------------------------------- drawing

// The shield's data pins are D2-D7 and D8-D9; A1 tells it to read them.
static uint8_t restC, restB;            // the other pins on those ports

static inline void put(uint8_t b) {
  PORTD = b | 0x03;                     // D0 and D1 are the serial port's
  PORTB = restB | (b & 0x03);
  PORTC = restC;
  PORTC = restC | _BV(1);
}

static void fill(uint16_t color, uint16_t count) {
  uint8_t high = color >> 8, low = color;
  uint8_t strobe = restC, rest = restC | _BV(1);
  if (high == low) {
    put(high);
    PORTC = strobe; PORTC = rest;
    while (--count) { PORTC = strobe; PORTC = rest; PORTC = strobe; PORTC = rest; }
    return;
  }
  uint8_t highD = high | 0x03, highB = restB | (high & 0x03);
  uint8_t lowD = low | 0x03, lowB = restB | (low & 0x03);
  do {
    PORTD = highD; PORTB = highB; PORTC = strobe; PORTC = rest;
    PORTD = lowD; PORTB = lowB; PORTC = strobe; PORTC = rest;
  } while (--count);
}

static uint16_t seen[64];

static inline uint8_t place(uint16_t color) {
  return (uint8_t)((uint8_t)(color >> 8) * 5 + (uint8_t)color * 11) >> 2;
}

static void drawBlock() {
  sumA = sumB = 0;
  uint16_t x = take16(), y = take16(), w = take16(), h = take16();
  if (failed || !w || !h || x + w > (uint16_t)tft.width() || y + h > (uint16_t)tft.height()) {
    failed = true;
    return;
  }
  tft.setAddrWindow(x, y, x + w - 1, y + h - 1);
  uint16_t color = 0;
  tft.pushColors(&color, 0, true);      // what follows is pixels
  PORTC = (PORTC | _BV(0) | _BV(1) | _BV(2) | _BV(4)) & ~_BV(3);
  restC = PORTC & ~_BV(1);
  restB = PORTB & ~0x03;

  memset(seen, 0, sizeof seen);
  uint32_t left = (uint32_t)w * h;
  while (left && !failed) {
    uint8_t op = take(), n = op & 0x3F;
    if (op < 0x40) {
      uint16_t count = n < 62 ? n + 1 : n == 62 ? 63 + take() : take16() + 1;
      if (!count || count > left) { failed = true; break; }
      fill(color, count);
      left -= count;
    } else if (op < 0xC0) {
      if (op < 0x80) {
        color = seen[n];
      } else {
        uint8_t r = (color >> 11) + (n >> 4) - 2, g = ((color >> 5) & 0x3F) + ((n >> 2) & 3) - 2;
        uint8_t b = (color & 0x1F) + (n & 3) - 2;
        color = (uint16_t)(r & 0x1F) << 11 | (uint16_t)(g & 0x3F) << 5 | (b & 0x1F);
        seen[place(color)] = color;
      }
      put(color >> 8);
      put(color);
      left--;
    } else {
      if (++n > left) { failed = true; break; }
      left -= n;
      while (n--) {
        uint8_t high = take(), low = take();
        put(high);
        put(low);
        color = (uint16_t)high << 8 | low;
        seen[place(color)] = color;
      }
    }
  }
  PORTC |= _BV(3);
  uint8_t a = sumA, b = sumB;
  if (take() != a) failed = true;
  if (take() != b) failed = true;
}

// ------------------------------------------------------------------ main

static void sayNumber(uint16_t n) {
  char text[6];
  utoa(n, text, 10);
  say(' ');
  for (char *c = text; *c; c++) say(*c);
}

void setup() {
  uint16_t id = tft.readID();
  if (id == 0xD3D3 || id == 0xFFFF || id == 0) id = 0x9486;     // can't say; this is the most common
  tft.begin(id);
  tft.setRotation(1);
  tft.fillScreen(0);
  tft.setTextColor(0x7BEF);
  tft.setTextSize(2);
  tft.setCursor(tft.width() / 2 - 126, tft.height() / 2 - 8);
  tft.print(F("Waiting for Super13..."));

  UCSR0A = _BV(U2X0);
  UBRR0 = 1;                            // 1000000 baud
  UCSR0C = _BV(UCSZ01) | _BV(UCSZ00);
  UCSR0B = _BV(RXEN0) | _BV(TXEN0) | _BV(RXCIE0);
  for (const char *c = "S13"; *c; c++) say(*c);
  sayNumber(VERSION);
  sayNumber(tft.width());
  sayNumber(tft.height());
  sayNumber(BUFFER);
  say('\n');
}

void loop() {
  if (!arrived()) return;
  if (take() == 'B') drawBlock();
  else failed = true;
  if (lost) failed = true;
  say(failed ? 'E' : 'K');
  while (failed) {}                     // until the computer resets it
}
