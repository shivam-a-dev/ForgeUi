'use client';

import * as React from 'react';
import { FolderPlus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { CommonDialog } from '@/components/ui/common-dialog';

interface CreateCollectionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreate: (name: string) => Promise<void>;
}

export function CreateCollectionDialog({
  open,
  onOpenChange,
  onCreate,
}: CreateCollectionDialogProps) {
  const [name, setName] = React.useState('');
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = name.trim();
    if (!trimmed || isSubmitting) return;

    setIsSubmitting(true);
    try {
      await onCreate(trimmed);
      setName('');
      onOpenChange(false);
    } catch (err) {
      console.error('[CreateCollectionDialog] Error:', err);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <CommonDialog
      open={open}
      onOpenChange={onOpenChange}
      title="New Collection"
      icon={<FolderPlus size={18} />}
      description="Create a collection to organize documents, mockups, and brand assets for this project."
      maxWidth="md"
      footer={
        <>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onOpenChange(false)}
            className="text-xs"
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="default"
            size="sm"
            onClick={handleSubmit}
            disabled={!name.trim() || isSubmitting}
            className="rounded-xl text-xs font-medium px-4"
          >
            {isSubmitting ? 'Creating...' : 'Create Collection'}
          </Button>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="py-2">
        <Input
          autoFocus
          placeholder="e.g. Brand Guidelines, Wireframes..."
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="bg-[#141517] border-white/[0.1] text-xs text-white placeholder-neutral-500 focus:border-blue-500 h-9 rounded-xl"
        />
      </form>
    </CommonDialog>
  );
}

export default CreateCollectionDialog;
