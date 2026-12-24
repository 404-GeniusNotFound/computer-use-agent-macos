# Open Dictation

Hold a key, speak, and let go. Your words appear in the app you are using. It is an open-source take on [Wispr Flow](https://wisprflow.ai), for the Mac.

Your voice never leaves the Mac. An open speech model, [Parakeet Ultra](https://huggingface.co/moondream/parakeet-ultra), writes it down. The internet is needed once, to download the model.

It is a separate app from the agent in this repository. Neither needs the other.

## Set it up

You need a Mac with Apple silicon, macOS 14 or later, and Xcode or its command line tools (`xcode-select --install`) with Swift 6.

```bash
cd dictation
./build.sh
mv "Open Dictation.app" /Applications/
open "/Applications/Open Dictation.app"
```

A microphone icon appears in the menu bar. Then:

1. **Allow the microphone** when macOS asks.
2. **Allow pasting.** The app opens the right page of System Settings.
   - macOS 27.3 or later: under **System & App Protection Override**, click **+** and pick Open Dictation. Then choose the apps you dictate into, or **Override System Protections** for all of them.
   - Earlier versions: turn it on under **Accessibility**.
3. **Wait for the model**, about 600 MB. The menu shows how far it is.

Without step 2, dictation still works: the text goes to the clipboard and you press ⌘V.

After you build it again, macOS may ask for these permissions again, because the app is not signed with an Apple developer account.

## Use it

| Do this | What happens |
|---|---|
| Hold **⌃⇧Space** and speak | The text is typed when you let go |
| Tap **⌃⇧Space**, speak, tap again | The same, hands-free, for up to 10 minutes |
| Press **Esc** | Nothing is typed |
| Say "Monday at 6, wait, no, 9:30" | "Monday at 9:30" |
| Say "forty five percent" | "45%" |
| Say "scratch that" | The sentence before it goes |
| Say "new line" or "new paragraph", with a short pause on each side | A line break |

The menu has three other shortcuts, a copy of your last dictation, and Open at Login.

**My words.** Choose Edit My Words in the menu to teach it names and shortcuts, one per line:

```
LangGraph
sat vick => Sathvik
my email => me@example.com
```

**Every word.** "Um" and "uh" are left out. For no changes at all, choose Type Exactly What I Say in the menu.

**Nothing lost.** If a dictation was cancelled or could not be read, choose Write Last Recording in the menu.

**Speed.** It reads what you have said each time you pause. If you pause for a moment before letting go, the text is already there.

## What it does with your text

- It pastes, then gives you your clipboard back. If the other app doesn't take the text, it tells you and leaves the text on the clipboard.
- It types nothing into password fields, or into an app that came to the front after you finished speaking.
- It keeps no history. The last text, and a recording that has not been written yet, stay in memory until the next one or until you quit. Neither is saved to disk.
- The microphone is on only while you dictate.

## Limits

- English and 24 other European languages. **No Hindi or other Indian languages.**
- It does not rewrite whole sentences, as Wispr Flow does. Corrections work for times, numbers, days and months, and when you say "scratch that".
- The text appears when you finish, not word by word.

## What has been tested

On a Mac at GitHub, with the Mac's own voices speaking:

| Test | What it does |
|---|---|
| `tests/end_to_end.sh` | Presses the shortcut and looks for the words in TextEdit. Also hands-free, Esc, the clipboard, and no app taking the text |
| `tests/microphone.sh` | The same through the real microphone path, with a virtual cable as the microphone |
| `tests/accents.py` | Four sentences in American, British, Indian, Australian, Irish and South African voices |
| `tests/tidy.py` | Numbers, corrections and line breaks |
| `swift test` | The text rules and the shortcut |

Clean computer voices are an easy test. Not tested yet: a person's voice, background noise, a Bluetooth headset, the permission steps, macOS 27.3, and apps other than TextEdit.

## Credits

Speech model: Parakeet Ultra by Moondream, based on NVIDIA's Parakeet (CC BY 4.0). It runs through [FluidAudio](https://github.com/FluidInference/FluidAudio) (Apache 2.0). [Handy](https://github.com/cjpais/handy) and [OpenWhispr](https://openwhispr.com) (both MIT) were looked at for ideas, and no code was copied. This app is MIT, like the rest of the repository.
