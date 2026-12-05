// Public website settings. Fill these in when real details exist; empty values show a clearly
// the built-in SVG skyline (images) instead of invented content.
export const SITE = {
  // Dubai photography supplied by the owner (origin and licence not verified; not Propvera product imagery). Source files live in
  // frontend/photo-source/; `python scripts/make-photos.py` writes optimized WebP sizes and src/photoManifest.ts.
  // A slot whose file is missing shows the built-in SVG skyline. `focus` is the crop focal point (object-position).
  photos: {
    hero: { file: "sheikh-zayed-road", alt: "Dubai skyscrapers along Sheikh Zayed Road at dusk, with traffic and the metro below", focus: "62% 40%" },
    ctaphoto: { file: "cta-residence", alt: "Dubai skyline at dusk beside a luxury residential tower with lit balconies", focus: "50% 50%" },
    downtown: { file: "downtown-dubai", alt: "Downtown Dubai towers beside the water on a clear day", focus: "50% 40%" },
    residence: { file: "sheikh-gold", alt: "Gold-glass towers on Sheikh Zayed Road at dusk", focus: "40% 50%" },
    capabilities: { file: "sheikh-road", alt: "Sheikh Zayed Road and its metro station seen from above at dusk", focus: "50% 50%" },
    why: { file: "sheikh-towers", alt: "Dubai towers along Sheikh Zayed Road with the Burj Khalifa in the distance, at dusk", focus: "60% 50%" },
    cta: { file: "sheikh-cta", alt: "Dubai towers and Sheikh Zayed Road at dusk", focus: "50% 50%" },
    signin: { file: "sheikh-zayed-road", alt: "Dubai skyscrapers along Sheikh Zayed Road at dusk", focus: "60% 50%" },
  } as Record<"hero" | "ctaphoto" | "downtown" | "residence" | "capabilities" | "why" | "cta" | "signin", { file: string; alt: string; focus: string }>,
  // Required for CC BY / CC BY-SA photos; shown in the website footer when not empty.
  // e.g. { text: "Dubai Marina at dusk by Jane Doe", license: "CC BY 4.0", url: "https://commons.wikimedia.org/wiki/File:..." }
  imageCredits: [] as { text: string; license: string; url: string }[],
};
