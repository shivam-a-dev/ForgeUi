import { create } from 'zustand';

export type ModelTier = 'free' | 'pro';

interface ModelTierState {
  modelTier: ModelTier;
  hasUserSelectedTier: boolean;
  requestModalOpen: boolean;
  setModelTier: (tier: ModelTier, fromUser?: boolean) => void;
  setRequestModalOpen: (open: boolean) => void;
}

export const useModelTierStore = create<ModelTierState>((set) => ({
  modelTier: 'free',
  hasUserSelectedTier: false,
  requestModalOpen: false,
  setModelTier: (modelTier, fromUser = false) =>
    set((state) => ({
      modelTier,
      hasUserSelectedTier: fromUser ? true : state.hasUserSelectedTier,
    })),
  setRequestModalOpen: (requestModalOpen) => set({ requestModalOpen }),
}));
