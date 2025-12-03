import { atom } from 'jotai';
import { atomWithStorage } from 'jotai/utils';

// Files are NOT persisted - always fetched fresh from sandbox
export const filesAtom = atom<Record<string, string>>({});

// Only persist sandbox ID and preview URL (conversation context)
export const sandboxIdAtom = atomWithStorage<string | null>('lovable-sandboxId', null);
export const previewUrlAtom = atomWithStorage<string | null>('lovable-previewUrl', null);

// Active file doesn't need persistence (will default to first file)
export const activeFileAtom = atom<string | null>(null);
