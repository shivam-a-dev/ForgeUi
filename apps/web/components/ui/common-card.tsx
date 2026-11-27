// components/ui/common-card.tsx
'use client';

import * as React from 'react';
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from '@/components/ui/card';
import { cn } from 'cn';

export interface CommonCardProps extends Omit<React.ComponentProps<typeof Card>, 'title'> {
  title?: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  footer?: React.ReactNode;
  headerClassName?: string;
  titleClassName?: string;
  descriptionClassName?: string;
  contentClassName?: string;
  footerClassName?: string;
}

export function CommonCard({
  title,
  description,
  icon,
  action,
  footer,
  children,
  headerClassName,
  titleClassName,
  descriptionClassName,
  contentClassName,
  footerClassName,
  className,
  ...props
}: CommonCardProps) {
  const hasHeader = Boolean(title || description || icon || action);

  return (
    <Card className={className} {...props}>
      {hasHeader && (
        <CardHeader className={headerClassName}>
          <div className="flex items-center justify-between gap-2 w-full">
            <div className="flex items-center gap-2 min-w-0">
              {icon && <div className="shrink-0">{icon}</div>}
              {title && (
                <CardTitle className={titleClassName}>
                  {title}
                </CardTitle>
              )}
            </div>
            {action && <div className="shrink-0">{action}</div>}
          </div>
          {description && (
            <CardDescription className={descriptionClassName}>
              {description}
            </CardDescription>
          )}
        </CardHeader>
      )}

      {children && (
        contentClassName !== undefined ? (
          <CardContent className={contentClassName}>{children}</CardContent>
        ) : (
          children
        )
      )}

      {footer && (
        <CardFooter className={footerClassName}>
          {footer}
        </CardFooter>
      )}
    </Card>
  );
}
