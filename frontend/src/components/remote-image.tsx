import Image from "next/image";

/** Uploaded media from the API (covers, photos). Served as-is, not optimised. */
export function RemoteImage({
  src,
  alt,
  sizes = "(max-width: 620px) 100vw, (max-width: 1024px) 60vw, 40vw",
  priority = false,
  className,
}: {
  src: string;
  alt: string;
  sizes?: string;
  priority?: boolean;
  className?: string;
}) {
  return (
    <Image
      src={src}
      alt={alt}
      width={1200}
      height={900}
      sizes={sizes}
      priority={priority}
      className={className}
      unoptimized
    />
  );
}
