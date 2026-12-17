# Stretch Cloudflare first, then go local

The best fix is not a new provider. **Use Cloudflare's own free quota more carefully, add a small OpenVINO model on the CPU as the offline fallback, and treat every other cloud as bring-your-own-key paid overflow.** In late 2026 almost no cloud image API is free any more. Hugging Face free accounts get no Inference Providers credits. Gemini image models have no free tier. Together removed its free FLUX endpoint. Pollinations ended its hourly free credit in July 2026. On Cloudflare, FLUX.2 klein-4b costs about 104 neurons per 1024x1024 image, so the free 10,000 neurons cover roughly 80 to 95 images a day. One flux-2-dev retry at about 20 steps costs around 3,000 neurons, so each retry spends about 30% of the day's quota. I also found no evidence that dev's filter is more lenient. On the laptop (i7-1065G7, no NVIDIA GPU, 16 GB), only 1-step or 4-step SD-1.5-class models on OpenVINO's CPU plugin are fast enough to feel interactive. My estimate is 5 to 20 seconds per 512x512 image. FLUX-class local models take minutes. **The single best local model to try first is LCM Dreamshaper v7 on OpenVINO GenAI (`OpenVINO/LCM_Dreamshaper_v7-fp16-ov`, or `rupeshs/LCM-dreamshaper-v7-openvino-int8` with `rupeshs/taesd-ov`).** Prompt it for line art and pass the output through the app's existing threshold and vectorize stages. All laptop timings below are scaled from desktop benchmarks, because nobody has published numbers for this CPU.

## One-step SD-class models fit the laptop; FLUX needs minutes

The only solid speed data comes from FastSD CPU, which is built on OpenVINO and measured on a desktop Core i7-12700. With the TAESD tiny VAE, it reports **0.82 s for SDXS-512, 1.7 s for SD-Turbo and 2.5 s for SDXL-Turbo** per 512x512 image at one step. FLUX.1-schnell int4 took **4 min 30 s and needs about 30 GB of RAM**. FLUX.3 Image Klein int4 takes about 36 s at 4 steps and needs 8 to 9 GB ([FastSD CPU README](https://github.com/rupeshs/fastsdcpu)). Intel's own blog measured LCM Dreamshaper v7 at **6.54 s per image at 4 steps** on an 18-core i9. About a third of that time was the VAE decode, which is why TAESD matters so much ([OpenVINO blog](https://blog.openvino.ai/blog-posts/optimizing-latent-consistency-model-for-image-generation-with-openvino-tm-and-nncf)).

The i7-1065G7 has 4 cores at 15 W. My assumption is that it runs 3x to 5x slower than the i7-12700. It does have AVX-512, which OpenVINO uses. The table applies that factor, so treat the laptop column as estimates to check, not measurements.

| Model (OpenVINO repo) | Steps @ 512² | Desktop i7-12700 (measured) | i7-1065G7 (estimated) | RAM | Licence | Coloring LoRA? |
|---|---|---|---|---|---|---|
| SDXS-512 (`rupeshs/sdxs-512-0.9-openvino`) | 1 | 0.82 s | ~2.5–4 s | low | — | none; lower quality |
| SD-Turbo (`rupeshs/sd-turbo-openvino`) | 1 | 1.7 s | ~5–9 s | ~2–4 GB | Stability Community | none |
| LCM Dreamshaper v7 int8 (`rupeshs/LCM-dreamshaper-v7-openvino-int8`) | 4 | ~6.5 s (i9) | ~10–20 s | ~2 GB min | not verified here | none for SD 1.5 |
| SDXL-Turbo int8 (`rupeshs/sdxl-turbo-openvino-int8`) | 1 | 2.5 s | ~8–13 s, tight RAM | 4.4 GB download | Stability Community | ColoringBookRedmond-V2 (untested at 1 step) |
| FLUX.2 klein 4B int4 (`rupeshs/flux2-klein-4b-int4-ov`) | 4 | not published | minutes | 8 GB min | Apache-2.0 | none |
| FLUX.3 Image Klein int4 (`rupeshs/flux3-image-klein-int4-ov`) | 4 | ~36 s | ~2–3 min | 8–9 GB, 5.6 GB download | FLUX Kommunity | none |
| Sana Sprint 0.6B int4 (`rupeshs/sana-sprint-0.6b-openvino-int4`) | 1–2 | not published | unknown | unknown | unclear | none |

Sources: [FastSD CPU README](https://github.com/rupeshs/fastsdcpu), [HF rupeshs repos](https://huggingface.co/api/models?author=rupeshs&limit=200).

PixArt and Sana have **no published CPU timings at all**. SD 3.5 and Z-Image-Turbo are large enough that I would not expect them to be practical on this laptop, though that is also unmeasured. The Iris Plus G7 iGPU should not be the default device. OpenVINO's GPU support list names Iris Xe and Iris Pro but **not Iris Plus or Gen11** ([OpenVINO system requirements](https://docs.openvino.ai/system_requirements)). Users on the newer Iris Xe reported allocation failures above 4 GB. ONNX Runtime DirectML (`onnxruntime-directml` 1.24.4, cp313 wheel 25.1 MB) is the only other iGPU route, and I found no Stable Diffusion benchmark for it on Intel iGPUs ([PyPI](https://pypi.org/project/onnxruntime-directml/)). stable-diffusion.cpp supports CPU with AVX-512 and Vulkan and loads SD-Turbo, SDXL, FLUX.2 klein and FLUX.3 Klein GGUF files. It ships as a CLI or HTTP server with no Python bindings and publishes no speed numbers ([stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp)). Use the CPU by default. If you want to try the iGPU, run `ov.Core().available_devices` on the machine and time one fixed model on each device.

## OpenVINO GenAI keeps the PyInstaller build small

Packaging favours OpenVINO GenAI strongly. The `openvino` 2026.4.1 cp313 Windows wheel is **85 MB** and `openvino-genai` is **3.9 MB**. Both support Python 3.10 to 3.14 ([PyPI openvino](https://pypi.org/project/openvino/), [PyPI openvino-genai](https://pypi.org/project/openvino-genai/)). The `Text2ImagePipeline` officially supports LCM (`SimianLuo/LCM_Dreamshaper_v7`), SD 1.x/2.x, SDXL including `stabilityai/sdxl-turbo`, SD3/3.5, FLUX.1 schnell, FLUX.2 klein 4B and Z-Image-Turbo. Sana is not on the list ([OpenVINO GenAI supported models](https://openvinotoolkit.github.io/openvino.genai/docs/supported-models/)). Using it means the app needs no torch, diffusers or optimum-intel at runtime, which would otherwise add over a gigabyte and make builds fragile. Keep optimum-intel as a developer-only conversion tool.

My estimate for the bundle is about 100 to 150 MB plus models, with models downloaded on first run. PyInstaller will probably need `--collect-all openvino --collect-all openvino_genai --collect-all openvino_tokenizers`, because the plugin DLLs load dynamically. That flag set is unverified. Two things are still unconfirmed and are worth checking first: whether the rupeshs optimum-layout repos load directly in GenAI, and whether GenAI accepts TAESD in place of the full VAE. The official `OpenVINO/LCM_Dreamshaper_v7-fp16-ov` is the safest GenAI starting point ([HF](https://huggingface.co/OpenVINO/LCM_Dreamshaper_v7-fp16-ov/blob/main/README.md)).

## Coloring-book LoRAs exist mainly for SDXL, not the fast models

The best-maintained coloring-book style is **`artificialguybr/ColoringBookRedmond-V2`**. It is an SDXL 1.0 LoRA of about 171 MB, uses the triggers "ColoringBookAF, Coloring Book", is licensed CreativeML OpenRAIL-M, and gets about 7,000 downloads a month ([HF](https://huggingface.co/artificialguybr/ColoringBookRedmond-V2)). A working Space runs it at 20 steps with CFG 9 and no speed LoRA ([HF Space](https://huggingface.co/spaces/Walid-Ahmed/Coloring_Books/blob/main/app.py)), which would be too slow on this CPU. There is also an Apache-2.0 port for Z-Image-Turbo, `artificialguybr/COLORINGBOOK-REDMOND-ZIMAGE` ([HF](https://huggingface.co/artificialguybr/COLORINGBOOK-REDMOND-ZIMAGE/blob/main/README.md)).

The FLUX coloring LoRAs are trained on FLUX.1-dev. The prithivMLmods one used only 10 training images ([HF](https://huggingface.co/prithivMLmods/Coloring-Book-Flux-LoRA)). I found **no coloring-book LoRA for FLUX.2 klein, Sana, PixArt, SD-Turbo or a maintained SD 1.5 base.** Hugging Face's guide says to train klein LoRAs on the Apache-2.0 `FLUX.2-klein-base-4B` "so you can ship what you train" ([HF blog](https://huggingface.co/blog/black-forest-labs/flux-2-klein-lora)).

Stacking a speed LoRA with a style LoRA is supported. The LCM-LoRA blog shows 4 steps at guidance 0.5 with adapter weights 1.0 and 0.8, and notes that guidance 1 ignores negative prompts ([HF blog](https://huggingface.co/blog/lcm_lora)). SDXL-Lightning LoRAs run at guidance 0 ([HF](https://huggingface.co/ByteDance/SDXL-Lightning)). However, **no one has published a test of ColoringBookAF at 1 to 4 steps**. That leaves two practical paths. The first is LCM Dreamshaper with a line-art prompt: "<subject>, coloring book page, black and white line art, clean bold outlines, thick uniform lines, white background, no shading". The second is the heavier SDXL experiment: fuse ColoringBookRedmond-V2 plus Lightning or LCM-SDXL, then export to OpenVINO int8. Few-step models largely ignore negative prompts, so the threshold, morphology and speck-removal stage removes gray more reliably than prompt wording does. The app's existing vectorizer already does this job.

Licensing is workable but needs care. SD-Turbo and SDXL-Turbo fall under the Stability AI Community License. It is free below US$1M revenue, and redistribution requires a "Powered by Stability AI" notice ([Stability licence](https://stability.ai/community-license-agreement)). The SDXL-Turbo model card still says non-commercial, which conflicts with Stability's licence page ([HF](https://huggingface.co/stabilityai/sdxl-turbo)). FLUX.2 klein 4B is Apache-2.0, while klein 9B and FLUX.2 dev are non-commercial ([BFL](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence)). Sana 600M is tagged Apache-2.0 but also says "research purposes only" and carries Gemma terms ([HF](https://huggingface.co/Efficient-Large-Model/Sana_600M_512px_diffusers)). PixArt-Sigma is OpenRAIL++ and also research-framed ([HF](https://huggingface.co/PixArt-alpha/PixArt-Sigma-XL-2-512-MS/raw/main/README.md)). Downloading from the official repos at first run, rather than bundling the weights, avoids most redistribution duties.

For portraits, the local options are weaker. No fast local model does photo-to-coloring-page editing. FLUX.3 Klein's edit mode takes about 72 s even on the desktop. The practical offline portrait path is therefore the app's existing deterministic line-art pipeline. A self-hosted open-weight klein 4B did avoid the refusals Cloudflare produced in one report ([Cloudflare community](https://community.cloudflare.com/t/flux-2-klein-4b-error-3030-your-output-has-been-flagged-when-editing-clothing-pho/975929)). That makes local klein a slow but filter-free option for well-known faces.

## Free clouds have mostly closed; Cloudflare stays cheapest

Cloudflare Workers AI gives **10,000 neurons a day free, reset at 00:00 UTC, and charges $0.011 per 1,000 neurons after that** ([Cloudflare pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)). The costs below are worked out from the published per-tile rates.

| Cloudflare model | Neurons per 1024² image | Free images/day | Paid cost/image |
|---|---|---|---|
| flux-1-schnell (4 steps, text only) | ~58 (wording ambiguous; up to ~173) | ~60–170 | ~$0.0006–0.002 |
| flux-2-klein-4b | ~104 (+~21 with a photo) | ~80–95 (~300+ at 512²) | ~$0.0012–0.0014 |
| flux-2-klein-9b | ~1,364 | ~7 | ~$0.015 |
| flux-2-dev (~20 steps) | ~3,000+ (+~1,500 per photo) | ~3 | ~$0.033–0.046 |

Paid usage beyond the free tier needs the **$5/month Workers Paid minimum** ([Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)). At tens of images a day, klein-4b costs only cents on top of that.

The other free options have mostly disappeared. Hugging Face lists free users' monthly credits as "None", and PRO includes only $2 of credits a month ([HF pricing](https://huggingface.co/docs/inference-providers/pricing)). Every Gemini image model shows "Free Tier: Not available". Paid Gemini images start at about $0.034, and Morocco is a supported region ([Gemini pricing](https://aistudio.google.com/docs/pricing), [regions](https://aistudio.google.com/docs/available-regions)). Together removed `FLUX.1-schnell-free` in December 2025 and later dropped its other FLUX.1 models ([Together deprecations](https://docs.together.ai/docs/deprecations.md)). fal gives only one-time signup credits ([fal FAQ](https://fal.ai/docs/documentation/model-apis/faq.md)).

Pollinations is the only keyless option left. Its Classic `image.pollinations.ai` endpoint offers one model, a 768x768 maximum, a small logo and **one request every 45 seconds** on a best-effort basis. The keyed `gen.pollinations.ai` API is effectively paid since the hourly free refill ended on 2026-07-10 ([agentdeals.dev](https://agentdeals.dev/vendor/pollinations-ai)). Pollinations' docs say `sk_` keys must never ship inside a client app, and its safety filter is **off by default**, so the app should send `safe=true` ([Pollinations APIDOCS](https://raw.githubusercontent.com/pollinations/pollinations/main/APIDOCS.md)).

Cheap paid backups with photo-editing support include the following:

| Provider and model | Price |
|---|---|
| fal FLUX 2 Flash Edit | $0.005/MP |
| fal klein-4b edit | $0.01/MP |
| Runware FLUX 3 Klein | $0.0012 per 512² image |
| BFL FLUX 3 Image Klein | $0.008–0.009 per image |
| BFL / DeepInfra klein 4B | about $0.014 per 1024² image |

Sources: [fal pricing](https://fal.ai/pricing), [fal klein edit](https://fal.ai/models/fal-ai/flux-2/klein/4b/edit/llms.txt), [Runware](https://runware.ai/pricing), [BFL pricing](https://bfl.ai/pricing), [DeepInfra](https://deepinfra.com/pricing). Kontext costs $0.04 to $0.08. Every one of these needs a card and an API key, and none should be embedded in a distributed app. They belong behind a bring-your-own-key field.

## Portrait refusals are a Cloudflare property, not a model property

Cloudflare applies an output filter that cannot be configured. When it triggers, the API returns **error 3030, "Your output has been flagged"**. Community threads report it on benign klein-4b edits of cars and clothing, on klein-9b, and even on flux-1-schnell. Identical requests sometimes pass and sometimes fail ([Cloudflare community](https://community.cloudflare.com/t/workers-ai-flux-2-klein-identical-requests-intermittently-return-error-3030/973345)). A GitHub issue reports that prompts like "a man in his late 50s wearing a suit" trigger it, and that **no parameter relaxes the filter** ([issue #58](https://github.com/cloudflare/developer-platform/issues/58)). In one thread, garments with brand logos were flagged every time on both klein models. That suggests the filter also covers protected content, which could plausibly include famous faces. I found no report comparing flux-2-dev's strictness with klein's. The app's current dev retry is therefore expensive and unproven.

BFL's own API is more controllable. It exposes **`safety_tolerance` from 0 to 5 (default 2)** and does not charge for moderated outputs ([BFL help](https://help.bfl.ai/articles/4212278032-my-prompt-is-getting-moderated), [BFL pricing](https://bfl.ai/pricing)). DeepInfra exposes the same setting for BFL models ([DeepInfra](https://deepinfra.com/black-forest-labs/FLUX-2-klein-4b)). fal's checker can be disabled only on authorised accounts. Otherwise flagged images come back black with `has_nsfw_concepts` set ([fal](https://fal.ai/models/fal-ai/flux-2/klein/4b/edit/llms.txt)). Gemini blocks some real-person requests with IMAGE_SAFETY or IMAGE_PROHIBITED_CONTENT ([Vertex docs](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/gemini-image-responsible-ai)). No provider I found publishes an explicit policy on celebrity line art.

## Conclusion

The recommended fallback chain for each request is:

1. **Cloudflare `@cf/black-forest-labs/flux-2-klein-4b`, at 512 or 768 px rather than 1024.** Plotter line art gains little from 1024, and 512 px roughly triples the free daily count.
2. **On a 3030 error, retry klein-4b once** with a new seed, a more descriptive prompt and, for photos, a grayscale or edge-map version of the input. Replace the flux-2-dev retry, or allow it only when plenty of neurons remain. Each dev call costs about 30 klein calls, and there is no evidence it filters less.
3. **For text prompts, `@cf/black-forest-labs/flux-1-schnell`** as a cheap second Cloudflare model.
4. **Local OpenVINO fallback.** LCM Dreamshaper for text, and the existing deterministic line-art pipeline for portraits. This step has no quota and no filter, so it is the dependable answer for well-known faces.
5. **Optional bring-your-own-key paid tier.** BFL klein 4B or FLUX 3 Klein with a raised `safety_tolerance`, or fal FLUX 2 Flash Edit, or Cloudflare Workers Paid at $5/month.
6. **Pollinations Classic as a last resort for text only**, with `safe=true`, accepting the 768 px cap and logo.

Locally, start with **LCM Dreamshaper v7: `OpenVINO/LCM_Dreamshaper_v7-fp16-ov` through `openvino_genai.Text2ImagePipeline` on "CPU", or `rupeshs/LCM-dreamshaper-v7-openvino-int8` plus `rupeshs/taesd-ov` for speed.** Use 4 steps at 512x512 and guidance about 1. If it renders too much gray or detail, upgrade to `rupeshs/sdxl-turbo-openvino-int8` with a fused `artificialguybr/ColoringBookRedmond-V2`. The cleanest long-term licence choice is a self-trained coloring LoRA on `black-forest-labs/FLUX.2-klein-base-4B`.

The most important open question is still speed. Before committing, time one LCM image on the actual i7-1065G7, because every laptop number in this report is extrapolated from desktop benchmarks.
