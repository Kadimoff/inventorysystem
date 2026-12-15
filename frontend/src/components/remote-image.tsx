import Image from "next/image";

export function RemoteImage({ src, alt }: { src: string; alt: string }) {
  return (
    <Image
      src={src}
      alt={alt}
      width={1200}
      height={800}
      sizes="(max-width: 620px) 100vw, (max-width: 900px) 50vw, 33vw"
      unoptimized
    />
  );
}
