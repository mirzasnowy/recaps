import Image from 'next/image';

export const friends = ['mira', 'bima', 'oka', 'lila'] as const;

export function Friend({
  index,
  size = 46,
  priority = false,
}: {
  index: number;
  size?: number;
  priority?: boolean;
}) {
  return (
    <Image
      unoptimized
      width={size}
      height={size}
      priority={priority}
      src={'/images/' + friends[index % friends.length] + '.webp'}
      alt=""
      className="friend"
      draggable={false}
    />
  );
}

export function Face({ size = 32 }: { size?: number }) {
  return <Friend index={0} size={size} />;
}
