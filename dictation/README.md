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
| Say "new line" or "new paragraph", with a short pause on each side | A line break |

The menu has three other shortcuts, a copy of your last dictation, and Open at Login.

**My words.** Choose Edit My Words in the menu to teach it names and shortcuts, one per line:

```
LangGraph
sat vick => Sathvik
my email => me@example.com
```

"Um" and "uh" are removed from English. Turn that off in the menu if you want every word.

## What it does with your text

- It pastes, then gives you your clipboard back. If the other app doesn't take the text, it tells you and leaves the text on the clipboard.
- It types nothing into password fields, or into an app that came to the front after you finished speaking.
- It keeps no history. Only the last dictation is kept, in memory, until you quit.
- The microphone is on only while you dictate.

## Limits

- English and 24 other European languages. **No Hindi or other Indian languages.**
- It does not rewrite your sentences, as Wispr Flow does.
- The text appears when you finish, not word by word.

## What has been tested

`tests/end_to_end.sh` runs the real app on a Mac at GitHub (macOS 26). All of it passed on 23 December 2026. It presses the shortcut and checks that the words arrive in TextEdit, with a sound file of a Mac voice in place of the microphone. It also checks hands-free, Escape, the clipboard, and what happens when no app takes the text. `swift test` covers the text rules.

Not tested yet: a real microphone and voice, the permission steps, macOS 27.3, and apps other than TextEdit.

## Credits

Speech model: Parakeet Ultra by Moondream, based on NVIDIA's Parakeet (CC BY 4.0). It runs through [FluidAudio](https://github.com/FluidInference/FluidAudio) (Apache 2.0). [Handy](https://github.com/cjpais/handy) and [OpenWhispr](https://openwhispr.com) (both MIT) were looked at for ideas, and no code was copied. This app is MIT, like the rest of the repository.
