# AI Studio: SEO Expert, Thumbnail Studio, Competitors

Three dashboard tabs, per channel (pick the channel at the top). Code:
`src/ai_studio.py`; results are kept in the `ai_studio` table. Every AI step
runs as a background job (see Jobs), so refresh the tab when it is done.

## SEO Expert

- **Run SEO audit**: reads the channel's last 30 uploads (views, tags) and the
  competitors' best recent videos, then gives a score, strengths, problems with
  their fix, keywords (with search intent), title formulas and 8 next topics with
  a first-line hook. **Add to topics** writes that script into the channel's
  topic bank.
- **Load my videos → pick a video → Optimize this video**: three title options,
  a new description (source and credit lines are always kept), tags under
  YouTube's limit and three hashtags, with the reason for each change.
  **Apply on YouTube** changes only the ticked parts (title / tags / description).

## Thumbnail Studio

Cards in the channel's own designed style (doodle, mystery, future), drawn from
the video's title and an optional design direction. **Redraw with my text**
keeps the picture and changes the headline (no new AI picture). **Set on YouTube**
refuses a card whose shape does not fit the video or that fails the thumbnail
check, and stores it for the thumbnail check (`thumbnail_memory`). Each design
uses one picture from the free Cloudflare allowance.

## Competitors

Add competitor channel links, then **Analyse hooks**: from their best videos of
the last 30 days (views per day against their usual, title, the start of the
description, tags) the analyst gives the hook patterns and why they work, title
formulas, thumbnail text styles, gaps nobody covers, what underperforms, and
original hooks and titles for us. Nothing of theirs is copied, and the hooks
must be true (speculation framed as a question).
