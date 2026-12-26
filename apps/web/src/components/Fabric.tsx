// Displace the silhouette slightly and blend the same grain into the fabric.
export function Fabric({ id, miniature = false }: { id: string; miniature?: boolean }) {
  return (
    <filter id={id} colorInterpolationFilters="sRGB">
      <feTurbulence type="fractalNoise" baseFrequency=".32 .23" numOctaves="3" seed="8" result="noise" />
      <feDisplacementMap
        in="SourceGraphic"
        in2="noise"
        scale={miniature ? 2.5 : 10}
        xChannelSelector="R"
        yChannelSelector="G"
        result="edge"
      />
      <feColorMatrix
        in="noise"
        values={`1.6 0 0 0 -.3  1.6 0 0 0 -.3  1.6 0 0 0 -.3  0 0 0 0 ${miniature ? 0.24 : 0.4}`}
      />
      <feComposite in2="edge" operator="in" />
      <feBlend in2="edge" mode="soft-light" />
    </filter>
  );
}
