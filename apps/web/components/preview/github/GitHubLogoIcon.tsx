// components/preview/github/GitHubLogoIcon.tsx
'use client';

import githubIconAsset from '../../../../../docs/assets/github.svg';

const GITHUB_ICON_SRC =
  typeof githubIconAsset === 'string' ? githubIconAsset : githubIconAsset.src;

export function GitHubLogoIcon({ className }: { className?: string }) {
  return <img src={GITHUB_ICON_SRC} alt="GitHub" className={className} />;
}
