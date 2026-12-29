// Digest one bounded chunk at a time, then digest the ordered list of chunks.
export async function uploadFingerprint(file: Blob): Promise<string | undefined> {
  if (!globalThis.crypto?.subtle) return undefined;
  const chunkSize = 2 * 1024 * 1024;
  const chunks = Math.ceil(file.size / chunkSize);
  const digests = new Uint8Array(chunks * 32);
  for (let i = 0; i < chunks; i++) {
    const data = await file.slice(i * chunkSize, (i + 1) * chunkSize).arrayBuffer();
    const digest = await crypto.subtle.digest('SHA-256', data);
    digests.set(new Uint8Array(digest), i * 32);
  }
  const digest = await crypto.subtle.digest('SHA-256', digests);
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
}
