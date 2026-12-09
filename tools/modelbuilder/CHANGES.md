1.9.0
Back to the 1.6.1 look (Doc: "Bottom row of 1.6.1 is the closest so far. Roll back to there"). The face, skin, eyes, hair, light, outfit and render steps, and the starting face, are exactly as in 1.6.1. Each change from 1.6.2 to 1.8.3 stays in the history and can come back one at a time if it helps.
- Kept: Describe knows dark, dirty and ash blonde (1.8.3), plus the test that catches sliders hidden inside comments.
- Removed: dev/warp_fit.py (the measured face warp), which needs code that 1.6.1 doesn't have.
- A model that was saved before keeps her own sliders. Reset her to the starting face to get the 1.6.1 face.

1.8.3
- Describe understands "dark blonde", "dirty blonde" and "ash blonde". Before, they all became plain light blonde. Dark blonde is deeper and ashier (melanin 0.36, ash 0.3), with brows to match.

1.8.2
Doc: "The nose and upper lip are way off". Measured on face landmarks against the flat-lit front reference (lengths as a share of the eye distance):
- Nose tip: fuller and pointing a little down (tip width 0.6, tip down 0.35, septum angle -0.4, depth -0.4). The nose now reaches the photo's length (0.718 vs 0.716; it was 0.691), so the upper lip is no longer about 13% too long.
- Mouth: a little higher (mouth down 0.25, was 0.35), and the lower lip less thin (lower lip height -0.2, was -0.5; it measured 13% thinner than the photo).

1.8.1
Doc: "The nose and upper lip are way off". Measured from the front, the nose and lips are within about 5% of the photo in length and width. The problem was the skin colour, not the shape:
- The skin fixes for around the mouth were placed at a fixed 61 mm below the eyes, but her mouth is now 79 mm down. The scan skin's own mouth area therefore showed on her upper lip as a grey-green "milk moustache". These fixes now follow her actual mouth, found on the finished face, and the scan's mouth area is faded out from the nose down.
- The skin around the mouth is warmer (skin.perioral 0.8), and the painted upper lip is thinner (lip_shape upper 0.12), as in the photo.
- Tried and dropped: wider nostril wings and a fuller upper lip barely showed, and they made the nostrils show more from the front.

1.8.0
Measured face (Doc: "use whatever free tools you can"):
- New: a model can carry face_warp, a measured face shape. dev/warp_fit.py finds 468 face points (MediaPipe, free, offline) in the reference photos and in her own renders from the same angles (front and both three-quarters). It solves each point's 3D move from all the angles together, so depth is measured as well as the outline, and turns the moves into a smooth field that the body build applies after the sliders. Each run refines the one before.
- The blonde example, fitted twice against the flat-lit references: the landmark gap fell from 5.1% to 2.6% of the eye width from the front and from 4.3% to 2.8% at three-quarter. It stays about the same (1.7% to 2.2%) on the other three-quarter side. Her measured spec is blonde-example/model_spec-measured-face.json in the project files.
- The slider-only fit (dev/fit_face.py) could only close about 3% of the front gap. The sliders can't reach her exact shape; the warp can.

1.7.5
Doc: "It's getting worse". Side by side with the portrait, 1.7.3's fuller cheeks, wider chin and smaller lower lip made her face puffy and the mouth sad.
- Face: back to 1.7.2's slim face (cheek volume -0.35, chin width -0.19, chin bones -0.14, jaw drop -0.1, lower lip 0). The chin stays a little further back than in 1.7.2 (prominence -0.15, prognathism -0.3).
- Hair: hair.cheek_clear is off by default. At 0.04 it puffed the hair out at the temple in front and three-quarter views.
- Kept from 1.7.3 and 1.7.4: the lip shape, the shorter nose, the slimmer hips and the skirt fix.

1.7.4
Checked in profile against the flat-lit reference:
- Chin (Doc: "chin juts out too far forward"): pulled back (chin prominence -0.3, prognathism -0.5), so it sits softly behind the lower lip.
- Mouth: 1.7.3 had dropped the cupid's bow and lowered-corner settings by accident (a code comment swallowed them). Putting them back made her soft smile read sad, so they are now 0 on purpose. A new test catches sliders hidden in comments.
- Hair: the hair beside her cheek lies back toward the ear (hair.cheek_clear, 4 cm), so a profile shows her cheek and jawline, as in the reference. It used to hang over the cheek like a veil. From the front it still frames her face.

1.7.3
Checked against new flat-lit reference photos, which show the shapes without heavy shadows:
- Lips (Doc: "lips don't look right"): the lip colour now follows a drawn lip shape around her own lip seam, with a cupid's bow, a rounded lower lip and clean corners. The colour used to come from the lip-volume weights of the mesh, which also cover the skin under the lower lip, so it sat below the mouth as a stain and the upper lip had almost none. The colour is a little pinker (0.55, 0.25, 0.24) for new models, and there is a little less pout. Settings: skin.lip_shape, skin.lip_amount, skin.lip_rough.
- Face (Doc: "face shape is still off"): fuller lower cheeks and a rounder, softer chin. The lower face was a narrow V with hollow cheeks.
- Nose: shorter and less projecting in the three-quarter view, with a straight bridge and the tip turned up very slightly.
- Hips (Doc: "legs and hips need work"): slimmer, so the dress falls as a straight column, as in the full-body reference, instead of a pear shape.
- Dress: the skirt always clears her legs. The coarse base mesh let a fuller calf or knee show through near the hem as a skin-coloured hole.
- Lashes: new optional settings lashes.len, lashes.clumps and lashes.clump. The defaults are unchanged.

1.7.2
- Face (Doc: "too far out on the cheekbones"): cheekbones 0.2 (1.7.0 had 0.6) and a less diamond-shaped face (diamond 0.3, oval 0.5), so the cheeks no longer stick out at the sides. The slight hollow under them stays.
- Head: about 10% bigger (face width +0.27, length +0.66, depth +0.5). Measured on the full-body reference, her head was 15% too short and 10% too narrow for her body, which also made the shoulders look broad.
- Eyes: the cornea reflects (wet shine, catchlight) but no longer bends light. The glass dome bent the white of the eye at its rim into a bright ring round the iris, which was the main doll-eye look in close-ups. The iris now shows its texture and dark outer ring.
- Dress: mid-calf length (outfit.hem_below_knee_m, default 0.18 m), as in the full-body reference.
- Camera: the full-body camera is a little closer (4.2 m instead of 4.6 m), so she fills the frame as in the reference.

1.7.1
Close-ups compared with the portrait:
- Lips: a thinner upper lip and a slightly wider mouth. On face landmarks, mouth width / eye distance is now 0.92 (photo 0.93), upper lip 0.106 (0.099) and lower lip 0.170 (0.181). The upper lip had been 43% too full.
- Brows: fuller (1.3x the hairs, brows.density), sitting lower (lift 9 mm) and a little darker (melanin at least 0.55, brows.melanin_min). They read thin and faint before; 1.85x at melanin 0.68 looked drawn on.
- Eyes: the skin right round the eye is lighter (eyes.rim_rgb, now 0.5, 0.34, 0.3). The old colour drew a dark ring round each eye.
- Nose: a slimmer bridge (nose width1 -1.0, width2 -0.6), as in the photo.

1.7.0
Compared side by side with the reference photos:
- Light: the key light is smaller and further to the side, with a warm, low fill. Her lit cheek now measures 235 and the shadow cheek 171 (the photo: 237 and 172). Before, both sides were about 200, which looked flat and CG.
- Hair: hair from lower roots lies underneath and is a little darker (hair.under, default 0.6), so the gaps between the outer locks show depth. The blonde itself is a touch lighter to make up for it.
- Parting: the scalp takes the full root colour from 3 cm above the hairline. Before, the parting showed as a pale stripe of bare skin.
- Face (Doc: "cheekbones lack definition"): stronger cheekbones (0.6, was 0.06) with a slight hollow under them (cheek volume -0.35). 1.0 made a lump at the side of the face.
- Body: a shorter neck (neck length -0.4), and the dress neckline sits 3 cm higher, as in the half-body reference.
- Camera: half-body shots are framed tighter (1.32 m instead of 1.7 m), so she fills the frame as in the reference.

1.6.9
- Body (Doc: "shoulders and chest too broad"): the new starting body has the narrowest shoulders, a narrower ribcage and chest, and a smaller bust circumference (cup size still follows the description).
- Lips: a defined lip edge (skin.lip_edge). The soft lip weights had spread the colour into a wide pink band around the mouth.
- Hair colour: 1.6.8's golden blonde came out too orange; it is now a softer golden beige (0.36, 0.22, 0.11 at melanin 0.16).

1.6.8
- Hair colour: blonde is warmer and more golden (melanin 0.16 now gives 0.37, 0.195, 0.078), and the hair is a little shinier (hair.roughness, default 0.22). The old colour read olive-grey next to the photo's honey blonde.

1.6.7
- Camera: head shots are taken at f/8 instead of f/2.8. Wide open, only about 2 cm was sharp, so the hair beside her face blurred into a soft, painted-looking sheet. At f/8 single strands show, as in the reference photos.

1.6.6
- Face/hair: in the new starting face the ears lie closer to the head (ear wing -1, flap -0.5, size -0.3). The hair now falls close over them, as in the reference, instead of being pushed out into a wide helmet at ear level with the ears poking through.

1.6.5
- Hair: the front half of the hair now falls in front of her shoulders and onto the chest, framing the neck as in the half-body reference. Before, nearly all of it went behind the shoulders. New defaults: hair.front_depth 0.35 (how far back on the head the front locks start), hair.front 0.9 and hair.tuck 0.3.

1.6.4
Close-ups compared with the reference photos:
- Eyes: a real upper-lid crease and a slightly taller, almond-shaped opening (new starting face: eyelid fold concave 0.55, eye opening +0.3). Before, the lid had no fold at all.
- Brows: a narrower band of shorter hairs (brows.spread, default 0.9 mm; brows.hair_len, default 5 mm), set a little closer to the eye, and a shade darker for blonde hair. Before, they read as a fuzzy smudge.

1.6.3
Close-ups compared with the reference photos (Doc: "the eyeball lacks depth", "shadows across the nose", "less upturn of the tip of the nose"):
- Eyes: the iris is lit through the cornea. The clear dome blocked direct light, so the iris looked dull and painted on. The lids and socket also shade the eyeball now (eyes.socket_shadow_m), so it reads as a ball set back in the head.
- Eyes: the smile squints less (eye slit 0.2, was 0.42), so the eyes are open like in the photo. Eye whites are lighter (they read grey-beige), and the rim around the eye is less red.
- Lashes are finer, sparser and darker (spec "lashes": density, curl, tilt, melanin_min, root_r, tip_r). Before, they read as an orange brush.
- Light: a bigger key light (4.5 m) and a stronger fill (40 W). The old key drew a dark band down the shadow side of the nose.
- Nose: the tip points forward instead of up (tip slider 0, was 0.4).
- Skin: pores show in colour and sheen as well as in the bump (skin.pore_cavity, skin.pore_depth).
- Skin: the photo skin fades out around the mouth (skin.photo_mouth_fade, skin.photo_mouth_r). The scan's own mouth area left a pale grey ring around her lips.
- New spec option "expression_units" fine-tunes single expression units on top of an expression.

1.6.2
Close-ups compared with the reference photos:
- Profile (Doc): the area under the nose where the upper lip meets is pulled in (philtrum, mouth depth and mouth position), and the nose projects a little more with a slightly lifted tip.
- Eyes: a catchlight, the soft round reflection of the key light up and to the left of the pupil (render.catchlight, 0 to 1). A big Cycles area light is too dim to show in the eyes, so the eyes looked dead; this is a softbox seen only in reflections, and only by the eyes (light linking); seen by the skin it made her look oily.
- Lashes are darker than blonde brows (they read as an orange fringe). Brows are fuller (1400 hairs) and a light brown for blonde hair.
- Skin: a soft warm tint around the mouth (skin.perioral); the skin there read grey-green next to the lips.

1.6.1
Checked against the six new reference photos of the blonde example:
- Light: the back light is off by default (render.rim, 0 to 1). Shining through the hair on her shoulders it burnt a white patch there and put an orange glow on the side of the nose; the reference photos have no back light.
- Hair: below the jaw the side hair goes further back, past the neck and onto her back, so her neck and shoulders show.
- Skin: pores are larger (about 0.8 mm apart, as in the close-up reference) and twice as deep, so they show in close-ups.
- Eye close-ups have no depth blur (even at f/8 only about 6 mm stayed sharp, which blurred the skin).
- Hair: the hairline comes further down at the temples (hair.temple_drop, default 3.5 cm), so the hair frames her face instead of showing a broad bare forehead.
- Face: new models start from a face FITTED to the blonde example's reference photos (front and three-quarter together) with a free face-landmark model, instead of hand-tuned sliders. The old start had brows 17% too high, a 15% narrow mouth and a pointed, doll-like chin. The fitting tool is dev/fit_face.py.
- Hair colour: light hair (melanin 0.3 or less) uses a direct golden-beige colour (hair.rgb, or derived from the melanin). The melanin model made blonde a saturated orange-olive; the photo's blonde is soft and beige.
- Hair shape: below the cheekbones the lengths fall close to her jaw and neck (hair.narrow 0.35, hair.narrow_x 9.2 cm) instead of flaring out from the ears like a tent.
- Hairline: the root-coloured scalp under the hair follows the hairline with a soft 2.5 cm fade (a hard band showed at the forehead), and the crown lies a little flatter (hair.crown_lift).
- Smile: the closed-mouth smile is 1.4x the old strength (1.8x showed a crease ring around the mouth).
- Light and skin: the key, fill and bounce lights are brighter and the fill is warm, not cool. New models start with a lighter, less orange skin tone. Her cheeks now measure within about 5% of the photo's brightness and colour (they were about 18% darker and too orange, and the shadows went grey).
- Face, second pass: refit on landmarks of her real render. The brows sit about 3 mm lower (brows.lift), the closed-mouth smile is stronger (see below), the upper lip is thinner and the lower face is longer; the mouth and chin now sit within 2% of the photo (they were 6% too high).
- "Blonde" in Describe is now a lighter honey blonde with a light ash tint (the strong ash turned it olive), and the brows are lighter to match.

1.6.0
More rounds against the finished photo:
- Backdrop: brighter warm taupe paper with a soft glow behind her (render.backdrop_glow, default 0.55); the rim, fill and bounce lights are gentler, so the lit side of the hair no longer burns out.
- Hair: a little less glossy, darker roots fade over a longer stretch, and the hair below the eyes eases behind the cheek.
- Skin: a touch more sheen; lips are a natural tint instead of a painted colour.
- Brows: closer to the hair colour (they were much darker than blonde hair).
- Shoulders: new models start with narrower, softer, sloping shoulders (they read broad, square and padded).
- Hair: strands keep the path they were pushed onto and are smoothed along their length, which removes the stray loop beside the cheek.
- Light: the key light is larger and closer to the camera, as in the finished photo; no dark band beside the nose.
- Expression: the soft smile relaxes the eyes more (they looked wide and staring).
- Head shape: the hair is fitted to her own skull, so it no longer builds a tall dome on the crown (hair.fit_skull). Most lengths fall behind the shoulders (hair.front, default 0.3).
- Hair: side hair eases back behind the jaw and ear from ear level down (hair.tuck, default 0.6), so the jawline and neck show as in the reference photos.
- Eyes, matched to the close-up reference: "blue" is a softer grey-blue, the eye whites are less bright, the lashes are finer, a little shorter and mid brown on blondes (they read as a dark brown fringe), and eye close-ups are shot at f/8 so the nose and lids stay sharp.
- Skin: pores are small pits instead of soft bumps.

1.5.0
Five rounds, each checked against the finished photo:
- Backdrop: warm taupe studio paper; the rim light no longer throws a bright streak on the wall.
- Dress: "dusty blue" / "steel blue" give the photo's deeper grey-blue; smooth crepe with a soft sheen, soft creases at the waist and under the bust, straps over the middle of the collarbones.
- Colour: renders use the Khronos PBR Neutral view, which keeps skin warm like a camera (AgX drained it to a pale grey-pink). Saved exposures get a matching offset; render.view and render.look override.
- Neck and collarbones: new models start with a slimmer, longer neck; the collarbones and the hollow above them are picked out by the light (body.collarbones, 0 turns it off).
- Hair and smile: "blonde" is a honey blonde with less red; the soft smile is a closed-mouth smile with the corners up and a hint of smile in the eyes.

1.4.6
- Lashes: finer, curled up, uneven in length and angle, gathered into small clumps, longest toward the outer corner, plus sparse short lower lashes (they read as a thick even comb).
- Hair lies closer to the head (it puffed out like a helmet).
- "Blonde" in the description means a richer mid blonde (it was nearly platinum).
- New models start with a narrower face and neck.

1.4.5
- Final photos are rendered without the noise filter (at 384 samples), which was smoothing away pores, skin texture and single brow hairs. The leftover fine noise reads as film grain. Portfolio renders take longer on the laptop. Previews stay fast and filtered. Settings: render.denoise and render.clean_samples.
- Camera focus sits exactly on the front of the nearer eye (it was about 1 cm in front of the eyes).

1.4.4
- Hair: each lock is a little lighter or darker (hair.lowlights, default 0.8), locks drift apart more and gather toward the ends, so the hair has depth instead of hanging as one even sheet.

1.4.3
- Face: new models start with adult proportions (longer face, lower forehead, slimmer cheeks, slightly longer nose) and a small, tapered feminine chin with a narrower jaw. The younger settings read as a doll.
- Light: head shots are lit by one dominant soft light (lower fill and bounce), shot at f/2.8, against a softly mottled backdrop instead of a flat grey.
- Hair: the hair over the ears eases out and back in smoothly (no step at the temples, no dark gap under the ear); below the eyes the hair falls behind the cheek.
- Photo look: every render gets fine sensor grain and a soft lens vignette (render.grain, render.vignette; 0 turns them off).

1.4.2
- Hair at full quality: no more stacked ridges at the crown (neighbouring locks now lie together as one combed surface near the scalp and only separate toward the ends), and the darker roots are ash-brown instead of orange.

1.4.1
- A thin wet tear line along the lower lids (real eyes always have one; the lid edge looked dry).

1.4.0
- Face: new models start with a slimmer, more sculpted face (narrower, defined cheekbones and chin, slimmer nose bridge, less full lips).
- Skin: the eye corners no longer glow orange, blush no longer spreads over the nose, the scalp at the hairline is ash instead of orange.
- Brows: a natural ash-brown colour a few shades darker than her hair (they were orange).
- Hair: more volume, separate locks instead of one smooth sheet, short ash roots instead of a wide orange band.
- Eyes: black pupils (a grey disc covered them), a real-size pupil with a warm ring, softer iris edge; lashes grow from the lid edge instead of floating above it.
- Light: bigger, softer key light, real fill and a reflector under the face. The harsh red shadow on the side of the nose is gone.
- Skin is less waxy (less light scatter) with stronger pores; lips have fine vertical lines; richer exposure for new models.
- Hair falls outside the ears (the ear poked through the hair as a flat pale shape on side views); eye corners are darker and less red.
- Freckled skins keep the freckles on the face; the body uses a clean skin from the same pack (legs and arms looked dirty).
- Dress top hugs her (no gap at the neckline). Hair beside the face lies along the cheeks instead of hanging as a flat curtain; fewer locks in front of the shoulders.
- Dress skirt hangs in soft folds that open towards the hem.
- Blue eyes are a deeper, greyer blue (they read as bright doll eyes).
- Natural pose: weight on one leg (free knee bent, hips over the standing leg), forearms turned so the hands rest towards the thighs, fingers gently curled (the hands looked like claws).
- Eye whites no longer show rings (the clear cornea now ends at the dark iris edge, and the eyeballs are smoother).

1.3.0
- Real photographed skin: the model now wears free CC0 MakeHuman photo skin textures (downloaded once by the laptop sync to C:\Instahoor\Assets\skins01), matched to her skin tone, with the photo's own pores and creases. Picks a freckled skin when she has freckles. Falls back to the old skin if the pack is missing. Works offline.

1.2.0
- Much better starting point in Blender: a real female body with ideal proportions (the base was androgynous), a natural starting face, lips with real shape and gloss, natural eyes, hair that lies on the head and falls over the shoulders, relaxed arms, matte dress with seams, sleek pointed pumps, softer studio light.
- All shape sliders up front: shoulders, bust (size, lift, spacing, shape), waist, hips, glutes, thighs, legs, plus more for lips, cheeks, jaw, nose and eyes. New heritage mix for face and body traits.

1.1.0
- New "Describe" tab: write her description (height, weight, cup size, hair, eyes, skin, outfit, heels) and the app sets her up. Free, works offline.
- Much more realistic Blender model: weight, muscle, bust and firmness sliders, a natural stance, a fitted midi dress option, pumps with stiletto heels, real lip shape, soft eye make-up and lash line, darker hair roots.
- Photo finish now uses her description, keeps her build, shoes and darker roots, and uses her first finished photo so every later shot is the same woman.

1.0.1
- Photo finish keeps the type and colour of her clothes but makes real fabric with clean hems (the test copied jagged hems from the render).
