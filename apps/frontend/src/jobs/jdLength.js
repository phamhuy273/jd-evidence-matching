// The backend refuses to extract or approve skills from a shorter JD.
export const MIN_JD_WORDS = 100;

export const countWords = (text) => text.trim().split(/\s+/u).filter(Boolean).length;
