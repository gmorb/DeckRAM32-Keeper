# Screen upgrade test (DeckHD / DeckSight)

**Status: never run on a real Deck.** Hidden unless the app is started with
`--screen-test`. Only for a **Steam Deck LCD with 32 GB chips fitted**.

It installs the screen maker's own 32 GB BIOS through the app's self-signed route,
so a certificate left by an earlier Flash 32 GB can't make the Deck ignore it.

## You need

- A BIOS backup copied off the Deck, and a CH341A programmer (1.8 V) you know how
  to use. If this goes wrong, that is the way back.
- A USB-C dock or adapter with a monitor, a keyboard, and the charger.

## Test 1: no new screen needed

This proves the BIOS part. It does not prove the new screen lights up.

1. Connect the monitor and check the desktop shows on it.
2. In Desktop Mode run `./DeckRAM32_Keeper-x86_64.AppImage --screen-test`.
3. Press **Back up BIOS**, then **Block / unblock updates** so updates are blocked.
4. Press **Screen upgrade (test)**, choose **DeckSight**, type `FLASH`, continue.
5. After the reboot, open the app and press **Finish 32 GB flash**.
6. The Deck's own screen is expected to stay black. Wait at least 10 minutes and
   watch the monitor.
7. Run **Verify live BIOS**. It should say *Screen support in the live BIOS:
   DeckSight*, and RAM should be about 31 GB.
8. Go back: **Screen upgrade (test)**, **Original Steam Deck screen**, then Finish
   after the reboot. The Deck's own screen should return.

**If Verify still says "original Steam Deck screen", the flash was ignored.** Stop
and send the Activity log.

## Test 2: with the new screen

Do steps 1-7 for your screen. Swap the panel only after Verify names it. Then check
picture, brightness, touch, sleep/wake and charging, and report each one.

## Report

App version, screen, BIOS before and after, RAM shown, the full Activity log from
both stages, and what each screen did.
