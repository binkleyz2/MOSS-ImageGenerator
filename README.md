# MOSS-ImageGenerator

> Built on **[MOSS-Image](https://github.com/OpenMOSS/MOSS-Image)** by the OpenMOSS team. This project is an independent Windows app and installer for their model; it isn't affiliated with or endorsed by them. See [Acknowledgements](#acknowledgements).

**Make AI pictures on your own Windows PC: no cloud service, no account, no per-image cost.**

MOSS Image Studio is a desktop app for the open [MOSS-Image](https://github.com/OpenMOSS/MOSS-Image) text-to-image model from OpenMOSS. It can also use **FLUX.2 Klein**, **FLUX.3 Image Klein**, **Z-Image Turbo** and **Qwen Image 2.1**, and it can **edit existing pictures** by instruction. Everything runs locally through [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp): fastest on an NVIDIA graphics card, and, new in 2.00b, also on AMD or Intel graphics (including the integrated graphics in most laptops) or on the processor alone, just more slowly. The optional **Nano Banana** cloud model runs on Google's servers with your own API key. It can also **animate a picture** into a short video clip, with Wan 2.2 on an NVIDIA card or, new in 2.2.0, on Google's servers from any computer. Also new in 2.2.0: **Nano Banana 3**. Type what you want to see, pick a size, and the picture is made on your machine.

![MOSS Image Studio in dark mode](docs/images/studio-dark.png)

## Features

- **Four models in one app.** Pick one from the **Model** list:

  | Model | Good at | Speed (1 MP picture) | Edits pictures | License |
  | --- | --- | --- | --- | --- |
  | **MOSS-Image SFT** (installed by default) | Detailed scenes, readable text | about 40 s | Yes | Apache-2.0 |
  | **FLUX.2 Klein 4B** (optional, 8.6 GB) | Photos and general pictures, very fast | about 10 s | Yes | Apache-2.0 |
  | **FLUX.3 Image Klein** (optional, 10.4 GB) | More detail, better edits, good text; best with full descriptions | about 14 s (5 MP in about 75 s) | Yes | FLUX Kommunity (non-commercial; small businesses under $5M revenue OK) |
  | **Z-Image Turbo** (optional, 6.9 GB with FLUX, 11 GB without) | Realistic photos, good English text, very fast | about 14 s (5 MP in about a minute) | Painted areas only\*\* | Apache-2.0 |
  | **Qwen Image 2.1** (optional, 14 GB) | Text in pictures, complex layouts | about 40 s | Yes\* | Qwen Research (non-commercial) |
  | **Noct Q V4** (optional, 7.3 GB with Qwen Image, 13 GB without; **adults only**) | Uncensored: nudity and explicit scenes of adults | about 30 s | No: new pictures only | Qwen Research (non-commercial) |
  | **Nano Banana 3** (optional, Google cloud) | Google's newest: following detailed instructions, editing, painted areas, see-through backgrounds | about 11 s in our test | Yes | Google Gemini API terms; about $0.03-0.11 per picture |
  | **Nano Banana 2.1** (optional, Google cloud) | Following detailed instructions, editing | usually 10-40 s | Yes | Google Gemini API terms; about $0.03-0.11 per picture |

  \*\*Z-Image Turbo can change a painted area (**Paint area...**) but can't follow edit instructions; its editing version isn't released yet.

  \*Qwen edits normal pictures well, in about 50 s at 1 MP. Very dark pictures can come out over-brightened, so use MOSS or FLUX for those.
- **Edit a picture by instruction.** Choose **Edit a picture**, pick any PNG or JPEG, and describe the change, e.g. *"Change only the orange cat to a black cat. Keep everything else unchanged."* The rest of the picture stays as it was.
- **Adjustable sections (new in 1.12).** Drag the divider under any part of the window up or down to give it more or less room. A part that's too short for its contents scrolls. The heights are remembered.
- **Reference pictures.** Add photos of people, things, places or a style, then describe the picture to make from them, e.g. *"the woman from picture 1 riding the bicycle from picture 2 down the street from picture 3"*. Works with FLUX.2 Klein, FLUX.3 Klein, Qwen Image and Nano Banana, in new pictures and edits.
- **Set as wallpaper.** Put a picture on your desktop: one slice per monitor, spanned across all of them, the same picture everywhere, or one screen only. **Put my previous wallpaper back** undoes it.
- **Wallpaper of the day.** Optionally makes a fresh wallpaper every morning from your prompts, varied by the prompt enhancer, and sets it. It's off until you turn it on.
- **AI upscaling.** Real-ESRGAN makes screen panoramas sharp instead of soft when they're enlarged to full resolution. **Upscale** also makes a 2x or 4x copy of any picture, on this PC for free or with Google (Nano Banana 3, about $0.05-0.34).
- **Gallery.** Browse everything you've made, search by prompt, filter by model. Right-click a picture to reuse its settings, edit it, describe it or open it. New pictures appear by themselves within a few seconds, even ones made by wallpaper of the day or phone access. It also lists the photos sent from phones.
- **Animate a picture.** Turn any picture into a short video clip (3 or 5 seconds, 16 frames a second) with [Wan 2.2](https://github.com/Wan-Video/Wan2.2) image-to-video, running on this PC. Describe the motion (*"rain falls, neon signs flicker, the camera slowly pushes in"*) and the clip starts from your picture. **Fast** takes about 3 minutes for 5 seconds on an RTX 4070 Ti SUPER with the 4-step [Lightning](https://huggingface.co/lightx2v/Wan2.2-Lightning) add-on; **Best** (30 steps) takes about 22 minutes and moves more. Clips are saved as `.mp4` with a still next to them, so they show in the gallery, on phones and on the picture wall. Needs an NVIDIA card with 16 GB, 32 GB of RAM or more, and a one-time 30 GB download. Apache-2.0. **Cloud** has Google's [Gemini Omni 1.2 Flash](https://aistudio.google.com/docs/omni) make the clip instead, in 720p with sound, on any computer, for about $0.07 a second on your own Gemini API key.
- **Runs without an NVIDIA card (new in 2.00b).** On AMD or Intel graphics, integrated ones too, the app uses the Vulkan build of its engines; with no usable graphics chip it uses the processor. The installer and **Check for updates** pick the right build for the computer, and time estimates learn how fast it is. See [Without an NVIDIA card](#without-an-nvidia-card).
- **Picture wall (new in 1.13).** A website with all your pictures in one continuous wall, always on while the app is open, at `http://127.0.0.1:19123/`. Click a picture for its own page, with its prompt, settings and other pictures from the same prompt. It only shows pictures: nothing can be changed through it. Other devices can open it while phone access is on, with the same password.
- **Improve a prompt.** Turns a short idea into a detailed prompt, locally (Qwen 3.5) or with Gemini.
- **Queue, variations and compare.** Queue several pictures to run one after another, make 4 variations with different seeds, or **compare models** with the same prompt side by side.
- **Paint to edit.** In Edit mode, paint over just the area to change and describe what goes there. Everything you didn't paint is kept pixel for pixel, so text and details there can't change. Works with every model except Nano Banana 2.1.
- **See-through backgrounds (new in 2.2.0).** With Nano Banana 3, tick **See-through background** to get a PNG with nothing behind the subject, for logos, stickers and slides.
- **Text check.** When your prompt has words in "quotes", the app reads them back from the finished picture with the local Qwen3-VL vision model. If they're misspelled, it tries again with a new seed (up to 3 tries) and keeps the best one. It adds about 5 seconds per picture.
- **Keeps the words when you edit.** When you change a picture with an instruction and nothing is in quotes, the app reads the words in the original first and checks that the new picture still says the same thing.
- **Fixes just the wrong words.** If the words are still wrong after the tries, the app finds them in the picture, redraws only that strip with Qwen Image (in the same lettering), and keeps the rest pixel for pixel. **Fix words...** does the same for any picture you open.
- **Free text check for Nano Banana.** Google's pictures are checked on this PC too. Wrong words are fixed locally for free, and you're asked before any paid retry.
- **Advanced settings** per model: steps, guidance, sampler, a negative prompt, kept line breaks (to control text layout), and **style LoRAs**.
- **Layout boxes (MOSS).** Draw boxes to place things and text exactly where you want them, using MOSS-Image's own layout format.
- **Low-memory warning** before a big job if Windows is short on memory, instead of failing partway.
- **Phone access (new in 1.9: a full phone app).** Use the studio from an iPhone, Android phone or tablet on your home network or over WireGuard, with everything still running on the PC's graphics card:
  - make pictures with any model, shape, size, seed, count and advanced setting, or compare models;
  - **add photos from the phone (new in 1.12)** and choose what the PC should do with each one: edit it, use it as a reference, make a bigger copy, fix its words, write a prompt from it, set it as the PC's wallpaper, show it in the window, or just keep it;
  - edit a photo from the phone or a picture from the gallery, by instruction or by painting the area to change with your finger;
  - improve a prompt, or write one from a photo;
  - watch live progress, cancel, and manage the queue;
  - browse and search the gallery, then download, reuse, make variations, upscale, fix words, set the PC's wallpaper or delete (to the Recycle Bin).

  It's password-protected and off until you turn it on. Add it to the home screen for an app icon.
- **Write a prompt from any picture.** Pick a photo or an AI picture and the app writes a detailed prompt that recreates it, in a form all four models understand. Any readable text is copied in quotes.
  - It runs locally by default (free, private) with [llama.cpp](https://github.com/ggml-org/llama.cpp) and the Qwen vision files you already have; about 5-10 seconds.
  - Or use Google Gemini 3.5 Flash-Lite with your API key, about $0.001 per picture.
- **Check for updates.** Compares every downloaded model file with its source on Hugging Face (by SHA-256 checksum), the two engines with their latest GitHub releases, and the app itself with this project's latest release. Once a day the app checks quietly at startup and mentions anything new in the status line.
  - Updates install verified. Model files keep the old copy until the new one passes its checksum.
  - Engines are tested after installing and put back automatically if the test fails. There's also an **Undo** button for the image engine.
- **Prompt box with a live token count.** It counts with MOSS's own Qwen 3.5 tokenizer (exact for MOSS, close for the other models) and handles long, multi-line prompts with quotes and special characters.
- **Sizes and shapes.** Presets for common shapes (16:9, 9:16, 1:1, 4:3, 3:2, 21:9 ...) at four sizes, from about 1 MP (around a minute) up to about 5 MP, e.g. 3440 x 1440. You can also type a custom size.
- **Pictures that fit your screens.** The app detects your monitors and offers:
  - each screen on its own;
  - neighbouring screens together;
  - all of them as one panorama.

  Spanned pictures are drawn at the screens' exact shape and scaled up to full resolution. Each screen's part can also be saved as its own wallpaper file.
- **Change a detail, keep the picture.** Reuse a seed (the random number behind a picture) with a slightly changed prompt, and you get nearly the same picture with that one thing changed. There's a one-click **Make a variation** button, and you can load the prompt, size and seed from any earlier picture.
- **Details saved inside each picture** (EXIF / XMP):
  - title, authors, copyright and tags;
  - the date;
  - the generation settings;
  - **the full prompt as the Comment**.

  Windows File Explorer shows them under *Properties > Details*. A built-in editor changes them on any PNG or JPEG without touching the picture itself.
- **Output choices.** Save to any folder, as PNG or JPEG, optionally with a `.txt` file holding the prompt and its token count.
- **Light and dark themes**, or follow the Windows setting.
- **Progress and control.** Live step-by-step progress, a time estimate for each size, and Cancel.

## Examples

All of these were made locally on an RTX 4070 Ti SUPER.

A three-screen panorama (8560 x 1440, shown scaled down), made with MOSS-Image:

![Panorama across three screens](docs/images/example-panorama.jpg)

The same prompt with FLUX.2 Klein, at the same size, in 28 seconds:

![FLUX panorama across three screens](docs/images/example-panorama-flux.jpg)

**Edit a picture** with FLUX.2 Klein (*"Change only the orange cat to a black cat"*, 10 seconds):

| Original | Edited |
| --- | --- |
| ![Orange cat in a diner window](docs/images/example-edit-before.jpg) | ![The same picture with a black cat](docs/images/example-edit-after.jpg) |

Same seed, one word changed (*orange cat* to *black cat*):

| Original | Same seed, "black cat" |
| --- | --- |
| ![Orange cat in a diner window](docs/images/example-seed-before.jpg) | ![Black cat in the same diner window](docs/images/example-seed-after.jpg) |

## Requirements

**Windows** (the main version, built and tested on this setup):

- Windows 10 or 11, 64-bit.
- Graphics: an NVIDIA graphics card is fastest, ideally with 16 GB of memory; it's built and tested on an RTX 4070 Ti SUPER. On smaller cards the installer may fall back to a smaller model; see *Troubleshooting*. AMD and Intel graphics (integrated ones too) and computers without a usable graphics chip work as well, much more slowly; see [Without an NVIDIA card](#without-an-nvidia-card).
- At least 16 GB of memory (RAM). Without an NVIDIA card the models use the computer's own memory, so 32 GB is recommended there.
- About 13 GB of free disk space for the engine and MOSS-Image, plus 8.6 GB for FLUX and 14 GB for Qwen if you add them.
- An internet connection for the one-time download.

### Without an NVIDIA card

New in 2.00b. The engines come in three builds, and the installer picks one for the computer:

| The computer has | Build | Speed |
| --- | --- | --- |
| An NVIDIA graphics card | CUDA | Fastest: seconds to a minute or two per picture |
| AMD or Intel graphics, including integrated graphics | Vulkan | Minutes per picture; how many depends on the chip |
| No usable graphics chip | CPU only | Similar to a small integrated chip: minutes even for small pictures |

Measured on one of the slowest integrated chips there is, the Radeon graphics built into a Ryzen 5 7600X desktop processor (2 graphics cores), with 64 GB of memory:

| Job | Radeon in a Ryzen 5 7600X (Vulkan) | The Ryzen 5 7600X processor alone |
| --- | --- | --- |
| FLUX.2 Klein, 512 × 512 | 2.4 min | 2.5 min |
| FLUX.2 Klein, 768 × 768 | 4.3 min | not measured |
| FLUX.2 Klein edit with a reference picture, 512 × 512 | 3.7 min | not measured |
| MOSS-Image, 256 × 256 (50 steps) | 13.7 min | not measured |
| AI upscale, 512 × 512 to 2048 × 2048 | 4.2 min | not measured |
| Write prompt from a picture (Qwen 3.5) | 1 min | not measured |
| Improve a prompt (Qwen 3.5) | 41 s | not measured |
| Text check, read and find (Qwen3-VL) | 1 min | not measured |

For comparison, an RTX 4070 Ti SUPER makes that MOSS-Image test picture in 10 seconds. Newer laptop chips, such as AMD's Radeon 780M and 890M (12 to 16 graphics cores) or Intel Arc graphics, should be several times faster than this one, but they haven't been tested yet.

Tips for slower computers:
- **Pick a fast model.** FLUX.2 Klein (4 steps) and Z-Image Turbo (8 steps) are much quicker than MOSS-Image (50 steps) or Qwen Image (40 steps). Add them with `download-models.ps1`.
- **Start at Standard size (~1 MP).** Time grows faster than the picture size. To fill a big screen, make it smaller and let **Scale up** enlarge it.
- **The time estimate learns.** Before the first picture it's a rough guess; after each picture it's based on how fast this computer really is.
- **Memory is shared.** Integrated graphics use the computer's own memory, and Windows lets them use about half of it. With 16 GB, close other big programs and keep to smaller sizes.
- **The prompt tools work too.** Improve, Write prompt and the text check use the same build of llama.cpp; on the chip above each took under a minute.

If the engines came from another computer (for example a copied folder), the app says so in its status line, and **More ▾ > Check for updates** offers the build this computer needs. The old engines are kept, and **Undo last image-engine update** puts the previous image engine back.

**Mac** (new in 1.8; see [On a Mac](#on-a-mac-apple-silicon)):

- A Mac with Apple Silicon (M1 or newer), ideally with 24 GB of memory or more, and a recent macOS.
- Python 3.11 or newer with Tk (from Homebrew or python.org), and the GitHub CLI to download this private project.

## Quick start

1. **Download this repo**: *Code > Download ZIP* and unzip it, or `git clone` it.
2. **Run the installer** from the repo folder. It downloads the engine and models (about 12 GB) into a `moss-image-pc` folder next to itself and makes a test picture. If the download is interrupted, run it again and it resumes.

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\installer-moss-image.ps1
   ```

3. **Download `MOSS-Image-Studio.exe`** from the [Releases page](../../releases/latest). Put it in the `moss-image-pc` folder, or in the repo folder next to it, and double-click it. A desktop shortcut to it is handy.

   The `.exe` isn't code-signed. The first time you run it, Windows SmartScreen may say *"Windows protected your PC"*; click **More info > Run anyway**.

4. **Optional: add more models.** Run `download-models.ps1` and pick any of:
   - the editing add-on for MOSS (1.4 GB);
   - FLUX.2 Klein (8.6 GB);
   - FLUX.3 Image Klein (10.4 GB);
   - Z-Image Turbo (6.9 GB; it shares one file with FLUX.2 Klein, so 11 GB if you don't have FLUX);
   - Qwen Image 2.1 (14 GB);
   - Noct Q V4, uncensored, adults only (7.3 GB; it shares files with Qwen Image 2.1);
   - the AI upscaler, Real-ESRGAN (67 MB).

   Each download is checked against Hugging Face's published size and checksum.

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\download-models.ps1
   ```

5. **Optional: Nano Banana (Google cloud).** This model runs on Google's servers, not your PC.
   1. Get a Gemini API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey). Image generation needs billing turned on.
   2. In the app, choose **Nano Banana 3** (or **2.1**) and click **API key...**. The key is stored encrypted, readable only by your Windows account. Setting the `GEMINI_API_KEY` environment variable works too.

   Each picture is billed to your key: about $0.03 at 1K, $0.05 at 2K, $0.11 at 4K (Google also bills the model's thinking, usually about a cent more). Your prompt, and the picture when editing, is sent to Google, and Google adds its invisible SynthID watermark. Nano Banana has no seeds, so every picture is new.

If the app opens with a message that the engine or models weren't found, it's in the wrong folder or the installer hasn't finished. The message lists exactly what's missing.

## On a Mac (Apple Silicon)

New in 1.8 and not yet tested on a real Mac; please report what the self-check says.

The Mac version runs the same app with Apple Silicon builds of the same engines (stable-diffusion.cpp and llama.cpp, using the Mac's graphics chip through Metal) and the same model files.

1. **Install Python with Tk and the GitHub CLI.** With [Homebrew](https://brew.sh):

   ```bash
   brew install python@3.13 python-tk@3.13 gh
   gh auth login
   ```

2. **Download the project:**

   ```bash
   gh repo clone binkleyz2/MOSS-ImageGenerator
   cd MOSS-ImageGenerator
   ```

3. **Run the installer.** It sets up Python, downloads both engines and MOSS-Image (about 11 GB), offers the extra models, makes **MOSS Image Studio** in your Applications folder, and runs a self-check:

   ```bash
   ./install-mac.sh
   ```

   To name the extra models up front: `./install-mac.sh flux flux3 zimage`. Add more later with `./download-models.sh`.

4. **Send the report.** The self-check saves *MOSS Mac check.txt* on your Desktop. It lists your Mac, memory, screens, whether both engines start, a test picture and how long a 1024 x 1024 picture took. Run `moss-image-pc/tools/venv/bin/python moss-image-pc/tools/mac_setup.py check --all` to time every model you've downloaded.

**What's different on a Mac:**

- **Memory is shared.** The graphics chip uses the Mac's own memory: macOS lets it use about two-thirds (about 16 GB on a 24 GB Mac). Every model fits at normal sizes, but the largest sizes may not; the app warns when memory is short. Quitting other apps, especially browsers, frees memory.
- **Speed.** Expect several times longer than on the RTX 4070 Ti SUPER. The time estimate starts with a guess and learns your Mac's real speed after a few pictures.
- **Wallpapers** are set for the current desktop (Space) of each screen. Spanning a picture across screens cuts it into one piece per screen.
- **Wallpaper of the day** uses a macOS launch agent instead of Task Scheduler, and the **Gemini key** is kept in the Keychain.
- **Right-click** (or Control-click) opens the Gallery menu; in **Paint area**, the right button or Shift-drag erases.
- **Updates.** **Check for updates** updates the engines and models as on Windows, and updates the app itself with `git pull` (using your `gh` sign-in).

## Using it

1. Pick a **Model**. Models you haven't downloaded yet are marked *(not downloaded)*.
2. Type or paste a prompt. Longer, descriptive prompts work well: say what's in the scene, the lighting and the style.
3. Pick a **Shape** and **Size**, or one of your screens.
4. Click **Make picture** (or press Ctrl+Enter). The estimate under the size shows how long the chosen model should take.
5. The picture appears on the right with its details. **Open picture** and **Show in folder** are below it.

**To change how tall the parts of the window are**, drag the short bar between two of them up or down.
- The sections next to the bar change first, then the ones beyond them. The prompt and the picture use whatever height is left.
- A section that's too short for its contents gets a scroll bar (the mouse wheel works too). Making the picture's details taller shows more of the comment.
- Double-click a bar to put that side's heights back to automatic. **More ▾ > Reset section heights** resets both sides.
- With **Show engine messages** on, the messages are a section you can resize too.

**To start from an existing picture**, click **Start from ▾ > Write a prompt from a picture...** under the prompt, or **Write a prompt from this** under the picture shown:
1. Choose the picture and the describer: Qwen on this PC, or Gemini in the cloud.
2. Pick **Detailed** or **Short**.
3. Click **Write prompt**. Edit the result if you like, then click **Use as prompt**.

The first time, the local describer offers to download llama.cpp (about 360 MB) from its official releases. It reuses the Qwen 3.5 vision files from the MOSS editing add-on, or Qwen Image's Qwen3-VL files.

**To make a picture from reference pictures** (a person, a thing, a place, a style):
1. Click **Add ▾** next to **Reference pictures** and choose the photos, or **The picture shown**. Big camera photos are fine: the model gets a smaller copy, turned the right way up.
2. Describe the new picture and call them **picture 1**, **picture 2** and so on, in the order shown. Click a thumbnail to show it, move it or remove it.
3. Choose the shape and size as usual, and click **Make picture**.

Each model takes a different number of pictures at once:

| Model | Pictures at once | Time with 3 (1 MP) |
| --- | --- | --- |
| FLUX.2 Klein 4B | 5 | about 15 s |
| FLUX.3 Image Klein | 5 | about 1 min |
| Qwen Image 2.1 | 3 | about 5 min (one picture: about 1 min) |
| Nano Banana 3 | 6 | not timed with 3 |
| Nano Banana 2.1 | 6 | usually 10-40 s |

MOSS and Z-Image Turbo can't use reference pictures (MOSS only pastes them together). **FLUX.2 Klein** is the quick one to try ideas with. Reference pictures also work in **Edit a picture**: the picture being edited is picture 1, so the references start at picture 2 (*"put the hat from picture 2 on the man"*). They can't be combined with a painted area.

**Noct Q (adults only, new in 2.3.0)** is an uncensored version of Qwen Image 2.1. It isn't downloaded unless you choose it, and it has limits the other models don't:
- It makes new pictures only. It can't edit pictures, change painted areas or use reference pictures, so it can't be used on photos of real people.
- It refuses prompts that mention anyone under 18.
- Its pictures, and pictures or clips made from them, stay off the picture wall and can't be set as wallpaper. They do show in the Gallery, including on phones signed in to phone access.

**To improve a short prompt**, click **Improve** under the prompt box. Check the result, then click **Use**.

**To make several pictures:** **Queue ▾** next to Make picture has these options:
- **Add to the queue:** queue the current settings to run later.
- **Make 4 variations:** the same prompt with four different seeds.
- **Compare models:** the same prompt with each model you tick, shown side by side.

**More ▾ > Queue** shows what's waiting and what's done.

**For wallpapers**, choose one of your screens (or **Screens: all**) as the Shape, then make the picture. Click **Set as wallpaper ▾** and choose **One per screen** for the sharpest result. To get a new one every day, use **More ▾ > Wallpaper of the day**.

**To animate a picture** (make a short video from it), show it on the right and click **Animate...** (or right-click it in the Gallery and choose **Animate**):
- The first time, click **Get the video files** (about 30 GB: Wan 2.2 from Hugging Face and FFmpeg from PyPI, each checked by its SHA-256 as it arrives). It downloads in the background; the window can stay open or be closed.
- Describe the motion: what moves, and what the camera does. There's no need to describe the picture again; **Start from the picture's prompt** fills in the prompt it was made with, if you'd like to edit that instead. Left empty, it gently moves and pushes in.
- Choose **3 seconds** or **5 seconds**, and **Fast** (about 3 minutes for 5 seconds) or **Best** (about 22 minutes, more movement, follows the prompt more closely). The clip keeps the picture's shape at about 480 x 832 (Wan 2.2's 480p size).
- Or choose **Cloud** to have Google make it: about $0.21 for 3 seconds or $0.35 for 5, billed to your Gemini API key. A 3-second clip took about 30 seconds in our test. It needs no download and no NVIDIA card. The clip has sound, and is always 16:9 or 9:16, so other shapes are trimmed. Your picture and motion text go to Google (the app deletes Google's copies once the clip is downloaded), and Google may refuse pictures of recognizable people. Cancelling doesn't stop Google's charge. You can ask for sounds in the motion text (*"soft rain, no music"*).
- Click **Animate now**, or **Add to queue** to run it after the pictures waiting there.

The clip is saved in the output folder as `wanvideo_<date>_<size>_<length>_seed<n>.mp4` (`omnivideo_...` for Cloud), with a still from its middle as a `.jpg` of the same name. The still holds the details (the motion prompt in the Comment, the settings, *"Animated from ..."* as the subject). **Open** under a still plays its video. On the phone, **Animate** is under each picture, videos have a play badge in the gallery, and they play in the viewer (Download saves the video). **Fast** and **Best** need an NVIDIA card for now: on other graphics a clip would take hours, and on a Mac they aren't available yet. **Cloud** works on all of them.

**To change only part of a picture**, choose **Edit a picture**, then **Paint area...**. Paint over the part to change (right-click erases), click **Use this area**, describe what should be there, and click **Edit picture**. Everything outside the painted area stays exactly as it was. With **Nano Banana 3**, the whole picture and the painted area are sent to Google, and the change is put back into your original. Google works at up to about 2K here, so in a bigger picture the painted part can look a little softer.

**To get text spelled right**, put the exact words in "quotes" and leave **Check the words come out right** ticked under the prompt. The app retries up to 3 times, then redraws just the wrong words. When editing, put any *new* words in quotes; otherwise the app expects the original's words to stay. These things help most:
- **Qwen Image**, **FLUX.3 Image Klein** or **Nano Banana**: they're much better at text than FLUX.2 Klein or MOSS (Z-Image Turbo is in between, and very fast);
- short quoted text;
- the **Standard** size, then **Scale up** for screens.

To make an existing picture sharper without redrawing it, use **Upscale ▾** instead. On this PC it can't change the words. **With Google (Nano Banana 3)** it redraws fine detail, so check small text afterwards; the menu shows the price.

**To fix the words in any picture**, open it and click **Fix words...**. Type what each piece of text should say, one per line, and click **Fix the words**. Only the misspelled text is redrawn, and the result is saved as a new copy ending in `_fixed`.

**To place things exactly (MOSS)**, open **Start from ▾ > Layout boxes**:
1. Drag boxes on the canvas.
2. Describe each box. Text boxes also get the exact words to write.
3. Describe the whole picture, then click **Use layout as prompt**.

Keep the same picture size when you make it.

**Advanced settings** are under **More ▾ > Advanced settings**:
- steps, guidance, sampler, negative prompt and line breaks;
- a **style LoRA** with its strength.

Put LoRA `.safetensors` files in `models\loras\styles`, and only use a LoRA with the model it was made for.

**To see everything on the picture wall**, click **More ▾ > Picture wall (website)**, or open `http://127.0.0.1:19123/` in a browser on this PC:
- Scroll, and more pictures keep loading. Very wide pictures cover several columns; some pictures are cropped a little so they fit together. **−** and **+** change the size.
- Search by prompt, model or name; show the newest or oldest first, or shuffle; and switch between the pictures made here and the photos sent from phones.
- Click a picture to open it. Its page has its own address, its prompt and settings, **Copy prompt**, **Full size** and **Download**, and a strip of other pictures made from the same prompt. Use the arrow keys (or swipe) to move through the wall, and Esc to go back.
- New pictures appear within about 15 seconds. If you've scrolled down, a **New pictures** button appears instead, so nothing moves while you look.

The wall is on whenever the app's window is open or minimized, even with phone access off, and it stops when you close the app. If another program is using port 19123, the status line says so, and the wall starts by itself once the port is free.

Who can see it:
- **On this PC**, any browser can, without a password. That includes other people signed in to this PC.
- **Other devices** can only while phone access is on and set to *Phones on my network or WireGuard can connect*. They use the phone access password, and your certificate if HTTPS is on: `https://<name>:19123/`, or `http://<this PC's address>:19123/` without HTTPS. Signing in to the phone app or the wall signs you in to both, and the phone app's **Gallery** has a link to the wall. If you allow phone access through a firewall by port, allow 19123 too. Like phone access, it isn't meant for the open internet.

**To use it from your phone or tablet:**

1. Open **More ▾ > Phone access**, set a password (8 characters or more), choose *Phones on my network or WireGuard can connect*, tick **Turn on phone access** and click **Save**.
2. Open the address it shows (like `http://192.168.1.20:8780/`) in the phone's browser, on the same Wi-Fi or over your WireGuard tunnel, and sign in. If Windows asks whether to allow network access, allow it for private networks.
3. For an app icon: on an iPhone, tap **Share > Add to Home Screen** in Safari; on Android, choose **Add to Home screen** (or **Install app**) in Chrome's menu.

The phone app has four tabs, and a way to add photos:

- **Add photos from this phone** (at the top of **Create** and **Gallery**) sends one or more photos to the PC.
  - After one photo, choose what the PC should do with it. After several, tap any of them in the gallery.
  - Photos are sent at up to 16 megapixels, without the phone's details (such as where they were taken). Edits and Nano Banana get a smaller copy, no bigger than the largest size the models make.
  - They're kept under **Gallery > Photos from phones**. On the PC, see **More ▾ > Photos from phones**.
- **Create**: the same choices as the window. That's new or edit, model, shape (including your screens), size, how many, seed, the word check, **Advanced** (steps, guidance, sampler, negative prompt) and **Compare models**.
  - To edit, choose **Photo from phone** (photos are shrunk to the largest size the models make) or **From the gallery**. Then type an instruction, or tap **Paint area** and paint over the part to change with your finger.
  - **Reference pictures**: add photos from the phone or the gallery (several at once), and call them picture 1, picture 2... in the description. Tap the cross on one to remove it.
  - **Improve** and **From a picture** run the prompt tools on the PC (or on Gemini, if you've added a key).
- **Queue**: what's waiting (remove items, run or stop the queue), prompt tools and copies in progress, and every picture finished since the app started. A bar at the top shows the current picture's progress and time left on every tab, with **Cancel**.
- **Gallery**: everything in the output folder, or the photos sent from phones, newest first, with search. Tap a picture to see it with its prompt and settings. From there you can **Download**, **Use prompt**, make **4 variations**, **Edit this**, **Use as reference**, make a **Bigger copy** (2x or 4x), **Fix words**, get a **Prompt from it**, **Show on the computer** (opens it in the window), **Set as wallpaper** on the PC, or **Delete** (to the PC's Recycle Bin).
- **More**: the PC's name, screens and models, **Put the computer's previous wallpaper back**, and **Sign out**.

The phone stays signed in for 30 days. **Sign out all phones** in the Phone access window signs every phone out, and so does changing the password.

Phones use the PC only while MOSS Image Studio is open there; minimizing it is fine.
- **Start minimized when I sign in to Windows** (in the Phone access window) keeps it available whenever the PC is on.
- Closing the window while phone access is on asks whether to minimize instead.
- The PC is kept awake while a picture is being made. The rest of the time, Windows' sleep settings decide whether phones can reach it.

Pictures from a phone go through the same queue as the window's, with the same models, settings and file details. Nano Banana asks on the phone before each paid request. Photos sent from a phone are kept in `outputs\uploads` until you delete them.

**HTTPS (optional, new in 1.10).** If you own a domain and have a certificate for it (a wildcard like `*.example.com` is easiest), phone access can use HTTPS. Your password and pictures are then encrypted on the network, the phone shows no "Not secure" warning, and the phone app gets these extras:
- **Save or share** in a picture's view, which opens the phone's share sheet (so **Save Image** puts it straight into Photos);
- Android installs it as a proper app.

To set it up:

1. Give the PC a name under your domain, like `badger.example.com`, with a DNS **A record** pointing to the PC's home address (the Phone access window shows it). Put the record in your Pi-hole's or router's local DNS (it then works for every phone that uses it, at home or over WireGuard), or with your domain's DNS provider (in Cloudflare, set it to **DNS only**, the grey cloud).
2. In **More ▾ > Phone access**, tick **Use HTTPS with my own certificate** and click **Choose...**. Pick the certificate, its private key and the CA bundle, either as one combined file or as several files selected together (text `.pem`, `.crt` or `.key` files; a key protected with a password isn't supported). The app checks that they match and copies them to `%APPDATA%\MOSS Image Studio`, readable only by you.
3. Type the name in **Address** (the window says whether it points to this PC), and click **Save**.
4. Open `https://<name>:<port>/` on the phone and sign in again. Phones that open the old `http://` address are sent to the new one. Add it to the home screen again if you had the old one there.

When you renew the certificate, save the new files over the old ones, and the app switches to them within a few hours without a restart. Or choose them again in the Phone access window. It warns three weeks before the certificate runs out.

**To check for updates**, click **More ▾ > Check for updates...**. The first check reads every model file once (about half a minute); later checks take a second. Tick what to install, then click **Install selected**. Updating the app itself uses the GitHub CLI (`gh`), signed in, because the project is private; the new `.exe` replaces the old one and the app offers to restart.

**To change one detail**, there are two ways:

- **Edit a picture** (any model; MOSS needs its editing add-on):
  1. Choose **Edit a picture** at the top, then **Use the picture shown** or **Choose...**.
  2. Describe only the change, e.g. *"Change only the X to Y. Keep everything else unchanged."*
  3. Click **Edit picture**. The new picture keeps the original's size and gets `_edit` in its name.
- **Same seed:** click **Make a variation (same seed)**, edit a few words of the prompt and make it again. The fewer words you change, the closer the picture stays.

Pictures are saved in `moss-image-pc\outputs` unless you choose another folder. The app remembers your choices in `moss-image-pc\tools\gui_settings.json`.

## Other ways to run it

**From source, instead of the `.exe`.** You need Python 3.10 or newer:

```powershell
cd moss-image-pc
python -m venv tools\venv
tools\venv\Scripts\python -m pip install -r tools\requirements.txt
tools\venv\Scripts\pythonw.exe tools\moss_gui.py
```

**Command-window launcher.** `moss-image-pc\MOSS Image.bat` is a simple text version:

1. Paste a prompt (several lines are fine) and type `/go`.
2. Pick a size.
3. Pick a seed: press Enter for random, type `last` to reuse the last picture's seed, or type a number.

## Building the .exe

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\build-exe.ps1
```

This builds `dist\MOSS Image Studio.exe` with PyInstaller, in its own build environment. To check a build end to end, run:

```powershell
& ".\dist\MOSS Image Studio.exe" --selftest .\selftest
```

It makes one small picture through the app and writes `selftest-result.json`.

## Troubleshooting

- **"Engine or models not found."** Run the installer, then put the `.exe` in `moss-image-pc` or the folder above it.
- **"Ran out of memory" on big sizes.** The app says how much memory Windows has free. To fix it:
  - Pick a smaller Size, or switch to FLUX, which needs the least memory.
  - Restart Windows if it has been running for days. Some Windows services slowly hold on to more and more memory, and the engine checks how much Windows can still promise before it starts.

  Pictures over 2 MP are already decoded in tiles to save memory.
- **Pictures take a very long time.** Without an NVIDIA card that's expected; see [Without an NVIDIA card](#without-an-nvidia-card) for faster choices. If the computer does have an NVIDIA card, check that the status line doesn't say the engine is built for other graphics; **Check for updates** fixes that.
- **The status line says the engine is built for other graphics.** The engines in `bin` and `llm-bin` don't match this computer's graphics. Use **More ▾ > Check for updates** and install the switch it offers (about 30-40 MB for AMD, Intel or CPU-only builds, about 1 GB for NVIDIA).
- **Antivirus warning about the `.exe`.** Some antivirus tools are wary of programs packaged with PyInstaller. You can build it yourself (see above) or run from source.
- **The installer fell back to the GGUF model.** The app and launcher expect the int8 model (`moss_image_sft_int8_convrot.safetensors`). Change the MOSS model file name in `PROFILES` near the top of `moss_gui.py`, and in `MOSS Image.bat`.
- **A model is marked *(not downloaded)*, or Edit says files are missing.** Run `download-models.ps1` and pick that model or the MOSS editing add-on.
- **Nano Banana says the key wasn't accepted (401), isn't allowed (403) or is out of quota (429).** Check the key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and that billing is turned on. Google has no free tier for image output.
- **Nano Banana returned no picture.** Google's content rules blocked the prompt. The app shows any reason Google gave.
- **"Write prompt" says the local describer isn't available.** Choose its *get the local describer* option to download llama.cpp. You also need the MOSS editing add-on or Qwen Image 2.1 from `download-models.ps1`, since those include the vision files it uses.
- **My wallpaper changed and I want the old one back.** Choose **More ▾ > Put my previous wallpaper back**, or the same item under **Set as wallpaper ▾**.
- **The phone can't reach the app.** Check these:
  - MOSS Image Studio is open on the PC (minimized is fine), and the PC isn't asleep;
  - phone access is on, set to *my network or WireGuard*;
  - the phone is on the same network or connected through WireGuard;
  - Windows Firewall allows the app on private networks.

  Without a certificate the page uses plain HTTP, so only use it on networks you trust or through the tunnel (or set up HTTPS, above).
- **With HTTPS on, the phone says the site can't be reached.** The phone can't look up the name. Check that the DNS record exists where that phone looks (a Pi-hole record only helps phones that use the Pi-hole). Plain HTTP on the PC's address still redirects there, so it doesn't help. Untick HTTPS if you need the old address back.
- **The phone warns that the certificate isn't valid.** The address must be covered by the certificate (a `*.example.com` certificate covers `badger.example.com` but not `a.badger.example.com`), and the certificate must not have run out. Include the CA bundle when choosing it, since many Android phones need it.
- **A photo from an iPhone won't open.** The phone app converts photos itself, so this is rare. If it happens, set **Settings > Camera > Formats** to *Most Compatible*, or send a screenshot of the photo.
- **The phone says the computer is busy.** A picture, upscale or word fix is using the graphics card. Pictures you ask for meanwhile wait in the queue and start by themselves. Prompt tools can use the Gemini cloud option instead.
- **The words come out misspelled.** If the text check still can't get them right in 3 tries and 2 redraws of the wrong words, it keeps the closest one and tells you what it read. **Fix words...** can try again. Try Qwen Image, shorten the quoted text, or make it at Standard size. The check needs the Qwen3-VL files that come with Qwen Image; without them it uses Qwen 3.5, which is less exact.
- **An edit keeps retrying because the words changed on purpose.** Put the new words in "quotes" in the instruction, or untick **Check the words come out right** for that edit.
- **The app update says it needs the GitHub CLI.** Install it from cli.github.com and run `gh auth login` once.
- **A style LoRA does nothing or makes a mess.** It was probably made for a different model. Use it only with the model it was made for.
- **An engine update failed its test.** The app puts the previous version back automatically and says so. Nothing else is needed; try again after the next release.
- **A Qwen edit looks over-brightened or harsh.** This happens with very dark pictures. Use MOSS or FLUX for those.

## What's in this repo

| Path | What it is |
| --- | --- |
| `installer-moss-image.ps1` | Downloads and sets up the engine and MOSS-Image, and makes a test picture |
| `install-mac.sh`, `download-models.sh` | The same for a Mac with Apple Silicon |
| `download-models.ps1` | Downloads the optional models: MOSS editing add-on, FLUX.2 Klein, FLUX.3 Image Klein, Z-Image Turbo, Qwen Image 2.1, Noct Q V4, AI upscaler |
| `moss-image-pc/tools/moss_gui.py` | MOSS Image Studio |
| `moss-image-pc/tools/moss_describe.py` | Write a prompt from a picture: local (llama.cpp + Qwen vision) or Gemini |
| `moss-image-pc/tools/moss_updates.py` | Checks and installs model and engine updates, verified, with undo |
| `moss-image-pc/tools/moss_extras.py` | Gallery, queue and compare, enhancer, upscaling, wallpaper of the day, paint-to-edit, layout boxes, advanced settings, phone access window |
| `moss-image-pc/tools/moss_wallpaper.py` | Sets Windows wallpapers per monitor or spanned (IDesktopWallpaper), with undo |
| `moss-image-pc/tools/moss_wallpaper_mac.py` | The same for macOS desktop pictures (AppKit) |
| `moss-image-pc/tools/moss_panes.py` | The window's sections: dividers to drag, and scrolling for short ones |
| `moss-image-pc/tools/moss_refs.py` | Reference pictures: per-model limits, and the smaller upright copies the engine gets |
| `moss-image-pc/tools/moss_platform.py` | What differs between Windows and macOS: screens, memory, keys, files, schedules |
| `moss-image-pc/tools/mac_setup.py`, `download_models.py` | Mac engines, app and self-check; model downloads |
| `moss-image-pc/tools/moss_remote.py` | The phone web server: sign-in, sessions, HTTPS certificates, files and the JSON API's routes |
| `moss-image-pc/tools/moss_phone.py` | Everything the phone app can see and do, run against the open window |
| `moss-image-pc/tools/moss_wall.py` | The picture wall website's server (it can only show pictures) |
| `moss-image-pc/tools/web/` | The phone app and the picture wall (HTML, CSS, JavaScript and home-screen icons) |
| `moss-image-pc/tools/moss_cloud.py` | Nano Banana and Cloud videos: Google Gemini API requests and the encrypted API key |
| `moss-image-pc/tools/moss_google.py` | Nano Banana 3's painted edits and bigger copies: prepares the pictures and puts the results back |
| `moss-image-pc/tools/moss_meta.py` | Reads and writes picture details (EXIF / XMP / PNG text) |
| `moss-image-pc/tools/prompt_info.py` | Token counter and prompt `.txt` writer used by the launcher |
| `moss-image-pc/MOSS Image.bat` | Command-window launcher |
| `packaging/` | Build script and version info for the `.exe` |
| `docs/images/` | Screenshots and examples for this page |

The engine, models, your pictures and settings are not stored in the repo.

## Acknowledgements

This project is built on **[MOSS-Image](https://github.com/OpenMOSS/MOSS-Image)** by the OpenMOSS team: a 5B-parameter image model with strong text rendering and layout generation. All of the picture-making ability comes from their model. This repo only adds a Windows installer, a launcher and a desktop app around it.

- MOSS-Image code and model weights: [OpenMOSS/MOSS-Image](https://github.com/OpenMOSS/MOSS-Image) on GitHub, [OpenMOSS-Team/MOSS-Image-SFT](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT) on Hugging Face. Licensed under Apache-2.0.
- The int8 model files the installer downloads come from [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image).

If you use MOSS-Image in your work, please cite the MOSS-Image technical report:

```bibtex
@misc{ai2026mossimagetechnicalreport,
      title={MOSS-Image Technical Report},
      author={MOSI. AI},
      year={2026},
      eprint={2610.23374},
      archivePrefix={arXiv},
      primaryClass={cs.CV},
      url={https://arxiv.org/abs/2610.23374},
}
```

MOSS editing uses the [MOSS-Image-Edit-HQ](https://huggingface.co/akhaliq/MOSS-Image-Edit-HQ) LoRA (`armV5`, Apache-2.0).

The optional models belong to their makers:

- **[FLUX.2 Klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)** by Black Forest Labs (Apache-2.0).
  - GGUF build by [leejet](https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF).
  - Text encoder: [Qwen3-4B](https://huggingface.co/unsloth/Qwen3-4B-GGUF).
- **[FLUX.3 Image Klein](https://huggingface.co/black-forest-labs/flux-3-image-klein)** by Black Forest Labs (FLUX Kommunity License: non-commercial use, plus commercial use of outputs by businesses under US$5M annual revenue).
  - GGUF build by [leejet](https://huggingface.co/leejet/flux-3-image-klein-GGUF).
  - Text encoder: [Qwen3-VL-4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF). It uses the FLUX.2 VAE the installer downloads.
- **[Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo)** by Tongyi-MAI, Alibaba (Apache-2.0).
  - GGUF build by [leejet](https://huggingface.co/leejet/Z-Image-Turbo-GGUF); VAE from [Comfy-Org/Z-Image-Turbo](https://huggingface.co/Comfy-Org/Z-Image-Turbo).
  - Text encoder: [Qwen3-4B](https://huggingface.co/unsloth/Qwen3-4B-GGUF), the same file FLUX.2 Klein uses.
- **[Qwen Image 2.1](https://huggingface.co/Qwen/Qwen-Image-2.1)** by the Qwen team (Qwen Research license: non-commercial use).
  - Files from [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1).
  - [Noct Q V4](https://huggingface.co/Noctaluna/Noct-Q-Uncensored-Qwen-Image-2.1) by noctaluna is a modified version (same license).
  - Text encoder: [Qwen3-VL-8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF).

**Animate a picture** uses **[Wan 2.2](https://github.com/Wan-Video/Wan2.2)** image-to-video (A14B) by the Wan team, Alibaba (Apache-2.0):
  - GGUF build by [QuantStack](https://huggingface.co/QuantStack/Wan2.2-I2V-A14B-GGUF); VAE from [Comfy-Org/Wan-2.2](https://huggingface.co/Comfy-Org/Wan-2.2).
  - Text encoder: [UMT5-XXL](https://huggingface.co/city96/umt5-xxl-encoder-gguf) (GGUF build by city96, Apache-2.0).
  - The 4-step [Wan2.2-Lightning](https://huggingface.co/lightx2v/Wan2.2-Lightning) LoRAs by lightx2v (Apache-2.0).
  - [FFmpeg](https://ffmpeg.org) writes the `.mp4`. It's a GPL build by gyan.dev from the [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/) package on PyPI, downloaded with the video files (not bundled).

**[Nano Banana](https://aistudio.google.com/docs/image-generation)** (Gemini image models) and **[Gemini Omni Flash](https://aistudio.google.com/docs/omni)** (Cloud videos) are Google's. They run on Google's servers under the Gemini API terms, with each user's own API key.

This project also relies on:

- [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) by leejet and contributors (MIT): the engine that runs the models
- [llama.cpp](https://github.com/ggml-org/llama.cpp) by ggml-org and contributors (MIT): runs the local picture describer and prompt enhancer, with Qwen 3.5 or Qwen3-VL
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) by Xintao Wang et al. (BSD-3-Clause): the AI upscaler (x4plus model)
- [Qwen3.5-9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) (GGUF build by unsloth): the text encoder
- FLUX.2 VAE: the image decoder
- Python, Tk, [Pillow](https://python-pillow.org) and Hugging Face [tokenizers](https://github.com/huggingface/tokenizers), bundled in the `.exe`

None of the third-party model files or engine binaries are stored in this repo. The installer downloads them from their original sources, and each keeps its own license.

## License

The code in this repo is licensed under the **GNU General Public License v3.0**; see [LICENSE](LICENSE). That license covers only the code in this repo, not MOSS-Image or the other projects above.

<details>
<summary>Light theme</summary>

![MOSS Image Studio in light mode](docs/images/studio-light.png)

</details>
