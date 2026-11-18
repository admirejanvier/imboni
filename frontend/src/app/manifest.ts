import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Imboni",
    short_name: "Imboni",
    description: "Citizen services and local administration (prototype).",
    start_url: "/portal",
    display: "standalone",
    background_color: "#f5f7fa",
    theme_color: "#0b5394",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
  };
}
