# Complaint taxonomy

The tag set used to label low-star reviews. It was found in the data, not decided in advance:

1. `extract_phrases.py`: DeepSeek rewrote every complaint in the 2,461 discovery reviews as a short phrase
   (6,467 phrases, 2.63 per review), with no categories given.
2. `cluster_phrases.py`: Beauty and Health were clustered **separately**. Each category's phrases were embedded
   (all-MiniLM-L6-v2) and grouped by KMeans into 25 clusters, and DeepSeek named each cluster from 10 of its phrases
   and said whether it matched one of the shared tags below.
3. By hand: the clusters were merged into tags, and each tag was marked fixable or not.

The tags come in three groups:
- **Shared tags**, the same name and definition in both categories, so the categories can be compared directly:
  overall judgements of the product (does it work, last, cost the right amount, match the listing, feel well made,
  is it easy to use), two problems both categories have (smell, leaking containers), and the order itself.
- **Beauty-only** and **Health-only** tags for complaints that only make sense for that category.
- `other` for a real complaint that fits none of them.

A review can have several tags. The discovery reviews are never used to report Q1 shares; those come from the
3,000 label reviews, so the tags are found on one sample and measured on another.

**Share** = discovery reviews of that category with at least one phrase in the tag's clusters
(Beauty 1,143 reviews, Health 1,305). It is a first estimate only. Shares add up to more than 100% because a review
has several complaints. Tags marked † include mixed clusters: KMeans sometimes grouped phrases by product part
("brush", "battery") rather than by problem, and each cluster was given whole to the tag of its main problem.
The real shares come from labeling each review.

**Fixable**: ✅ the brand can fix it (formula, design, materials, listing) · ⚠️ partly (shared with the seller,
the carrier or the price strategy) · ❌ not the brand's to fix.

## Shared tags (both categories)

| Tag | Definition (what counts) | Fixable | Beauty | Health | From clusters (B = Beauty, H = Health) |
|---|---|---|---|---|---|
| `not_effective` | Does not do its main job: no results, no relief, does not clean / cut / shave / hold, a weak or short effect, or a plain "does not work". | ✅ | 34.7% † | 29.0% † | B: not_effective ×3, poor_shave_performance, nails_dont_stay_on · H: not_effective, ineffective_cleaning, stops_working_early |
| `poor_durability` | It worked at first, then broke, wore out, ran out too fast or stopped working during normal use. | ✅ | 25.7% † | 23.0% † | B: broke_quickly, short_lasting, stopped_working, brush_poor_quality · H: broke_quickly, stopped_working, short_lifespan |
| `poor_value_price` | The price itself is the complaint: overpriced, not worth the price, cheaper elsewhere. Not "waste of money". | ⚠️ | 15.1% † | 20.3% | B: too_expensive · H: poor_value_price |
| `listing_mismatch` | Not what the listing showed or said: size, amount, color, ingredients or formula, fake or knockoff. | ✅ | 25.9% † | 16.1% † | B: not_as_advertised, wrong_color, smaller_than_expected · H: changed_ingredients, wrong_size |
| `cheap_material` | Cheap, thin or flimsy materials or build, judged on sight or first touch ("feels cheap", "junk"). | ✅ | 10.2% | 9.7% | B: poor_quality · H: flimsy_cheap_material |
| `hard_to_use` | Hard or awkward to use as designed: hard to open, hold, apply, assemble or adjust; a part or feature that does not work as designed. | ✅ | 27.0% † | 19.2% † | B: hard_to_use, snags_and_pulls_hair · H: hard_to_use, hard_to_assemble |
| `bad_smell` | Smell is bad, too strong, too weak, chemical, or not the scent described. | ✅ | 11.6% † | 7.7% | B: unexpected_scent · H: bad_smell |
| `container_leak` | The container or the product itself fails to hold its contents: leaks, will not seal, a pump / cap / dropper fails, bags tear or leak. | ✅ | (none) | 10.5% † | H: bags_tear_or_leak, leaks_from_product · B: no own cluster; Beauty leaks sit inside `leaked_or_unsealed_package`, given to `shipping_problem` |
| `shipping_problem` | The order arrived late, wrong or in bad condition: slow delivery, crushed or broken in transit, melted, wrong item, fewer packages than ordered, parts missing, opened, used, expired, dead batteries. | ⚠️ | 17.8% † | 13.6% † | B: wrong_or_missing_order, leaked_or_unsealed_package, bottle_damaged_or_leaked · H: damaged_or_tampered_packaging, batteries_dead_on_arrival |
| `return_problem` | The seller or Amazon refused or made hard a return or refund, poor customer service, seller behaviour. Not the customer missing the return window. | ❌ | 5.9% | 6.1% | B: return_problem · H: return_problem |

## Beauty-only tags

| Tag | Definition (what counts) | Fixable | Share | From clusters |
|---|---|---|---|---|
| `skin_hair_damage` | Harmed skin, hair, lashes or nails: rash, burning, itching, breakouts, irritation, hair made dry or brittle, hair or lash loss. | ✅ | 17.5% † | caused_skin_irritation, dried_out_hair, poor_lash_application |
| `bad_texture` | How it feels on skin, hair or nails, with no harm: greasy, sticky, gritty, clumpy, cakey, too thick or thin, leaves residue, hard to wash off. | ✅ | 11.7% † | unpleasant_texture |

## Health-only tags

| Tag | Definition (what counts) | Fixable | Share | From clusters |
|---|---|---|---|---|
| `side_effect` | Harmed the body: nausea, stomach pain, headache, other pain, gums cut by bristles, allergic reaction. | ✅ | 13.5% † | caused_side_effects, stomach_pain, harsh_bristles_gum_pain |
| `bad_taste` | Bad taste or aftertaste (supplements, drinks, oral care). | ✅ | 6.4% | bad_taste |
| `poor_fit` | Does not fit the body or the thing it goes on: too tight or loose, painful to wear, will not stay in place, keeps falling off. | ✅ | 19.2% † | too_tight_uncomfortable, does_not_stay_in_place |
| `inaccurate_reading` | A device whose job is to measure (scale, thermometer, blood pressure monitor) gives wrong or inconsistent readings. | ✅ | 3.5% | inaccurate_readings |

`other` (both categories): a real complaint that fits none of the tags above. No cluster was left over;
`other` catches what labeling finds later.

**Not a complaint**: 13 of the 2,461 discovery reviews (0.5%) have no complaint at all. They are praise given 1-2 stars
("Great product… Will buy again"). When labeling, such reviews get no tag, and their count is reported.

## Rules for close calls (used in the labeling prompts)

- **Arrived damaged vs. container fails**: crushed, shattered, melted or spilled because of shipping → `shipping_problem`.
  The container itself does not seal or its pump, cap or bag fails → `container_leak`, even when it is first noticed
  on arrival (powder coming out through the seal of an unbroken lid). Both if both are said.
- **Broke on arrival vs. broke in use**: damaged when it arrived → `shipping_problem`; broke or stopped while being used → `poor_durability`.
- **Cheap vs. broke**: "feels cheap / flimsy" on first look → `cheap_material`; it actually broke → `poor_durability`. Both if both are said.
- **Wears out fast**: batteries, brush hairs or a chain that do not last → `poor_durability`, not `not_effective`.
- **"Waste of money"**, "not worth it", "save your money" say the product is bad, not that the price is wrong: not
  `poor_value_price`; tag only the problem described. "Not worth $30", "overpriced" → `poor_value_price`.
- **Not effective vs. hard to use**: the main job fails → `not_effective`; it is hard to use, or one part or feature does
  not work as designed (an adjustment, a button, a fold) → `hard_to_use`.
- **A specific tag beats `not_effective`**: a measuring device that reads wrong → `inaccurate_reading`; a brace, mask or
  patch that will not stay on the body → `poor_fit` (Health).
- **Not effective vs. wrong product**: it is the advertised product but does nothing → `not_effective`; it is not what
  was advertised → `listing_mismatch`.
- **Harm vs. feel**: harm to the body → `skin_hair_damage` (Beauty) / `side_effect` (Health); an unpleasant feel with no
  harm → `bad_texture` (Beauty). Pain from a bad fit → `poor_fit` (Health).
- **Short count**: fewer units inside the package than listed → `listing_mismatch`; fewer packages than ordered, or parts
  missing from the box → `shipping_problem`.
- **Fake vs. expired**: "fake", "knockoff", "not genuine" → `listing_mismatch`; expired, opened or used on arrival → `shipping_problem`.

## Found in the data, not assumed

The list of types assumed before looking at the data was built around skin care. The data added `poor_durability`
(about a quarter of reviews in both categories), `hard_to_use` and `cheap_material`, because both categories sell many
tools and devices (clippers, brushes, chairs, thermometers). Clustering each category on its own brought out
complaints that only one category has: `inaccurate_reading`, `poor_fit` and `bad_taste` in Health, damage to hair and
lashes in Beauty. The assumed `fake_or_expired` turned out rare and was merged into `listing_mismatch` / `shipping_problem`.

## Examples (review text, shortened)

| Tag | Examples |
|---|---|
| `not_effective` | B: "This shampoo did not remove hairspray from my hair." · H: "Didn't work. My family and I still got bit by mosquitoes." · H: "Had a limited effect on my glassware." |
| `poor_durability` | B: "Stretched out in 2 days" · B: "I used for one year. The rotor no longer worked" · H: "Batteries go dead after about 2-3 weeks." |
| `poor_value_price` | H: "more expensive than the local store." · H: "I will use other cheaper that are sold in Walmart and Costco" · H: "THE PRICE IS TO MUCH AND NOT NICE AT ALL for the price" |
| `listing_mismatch` | B: "The color isn't as red as I thought, looks like a faded red." · B: "They look darker then in the picture in the ad." · H: "six tiny pre-cut sheets in it, not large enough to wrap anything" |
| `cheap_material` | B: "Made very cheaply, hollow cheap plastic!!!" · H: "These are the flimsiet plastic eating utensils I have ever purchased." · H: "Small rolls, super thin" |
| `hard_to_use` | B: "Stamp part for winged liner is not easy to use" · B: "kept getting Tangled in her hair while wet" · H: phrase "almost impossible to assemble" |
| `bad_smell` | B: "1 spray is so strong that it'll make your head hurt" · H: "Smells like black licorice. Blah!" · H: "The smell is awful and gives me congestion." |
| `container_leak` | H: "This tube did not work with our Aprilaire 400 it leaked." · H: phrase "every bag leaked through the sides" · H: phrase "started leaking after few uses" |
| `shipping_problem` | B: "Package was open on side like it was slit with a case cutter." · H: "Came melted together in one huge lump." · H: "I paid for 48 sani sticks, but received 24." |
| `return_problem` | B: "Very disappointing. And not RETURNABLE!!!" · H: "This is 15.00 overpriced and is not returnable." · H: "the sealing was open and I'm not able to return it" |
| `skin_hair_damage` | B: "I received an reaction form this product!" · B: "Ended up returning this because it made me break out so bad." · B: phrase "made hair feel very dry" |
| `bad_texture` | B: "It is cakey and it is not the right shade." · B: "a disagreably thick texture to spread on face" · B: phrase "felt greasy" |
| `side_effect` | H: "This product made me feel nauseated." · H: "These cut up your gums so much." · H: phrase "caused a headache" |
| `bad_taste` | H: "This had such a bad taste that neither I or my wife could drink a glass." · H: "Very bad after taste." · H: "Fishy taste and I found little benefit" |
| `poor_fit` | H: "none of them stayed in for long. They kept popping out." · H: "wouldn't securely attach to the two-bar walker at all." · H: phrase "painful even when loosened" |
| `inaccurate_reading` | H: "Shows my temp is 95.7 1st time, try again then shows 96.2" · H: "The display varies up to 8 pounds." · H: "Does not work accurately." |
