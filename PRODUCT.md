# Glimpse General

Find photos, video moments and spoken words across different projects without uploading originals.
The shipped library starts empty. Users choose the source folders. No client presets are enabled.

## Classification

Each new library imports 113 starting descriptions from vocabulary.json for four independent
questions. What is visible? Where is it? What is happening? How is it framed?
MobileCLIP compares each sampled frame to the prompts, including an unknown alternative.
Low scores can leave a category empty. A short video can miss brief events. A predicted
action reflects appearance in a still frame and does not verify motion. Treat labels as suggestions.

Search descriptions can go beyond the preset vocabulary. Use Labels to teach a new prompt
or rename, merge or remove a suggestion. Changes are local to this library. A taught label
competes within its category. This updates the vocabulary without retraining the model.
Use hand labels for editorial choices such as A-roll or B-roll, which depend on the edit.

## Next evaluation

Use held-out material from multiple projects. Track missing labels and incorrect suggestions
separately. Measure top-five retrieval, timestamp error and processing time. Split by shoot.
Keep client footage, generated previews and names out of source control.
