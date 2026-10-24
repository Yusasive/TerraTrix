import { cloneElement, isValidElement, type HTMLAttributes, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/** Minimal `asChild` support: merges className and props onto the single child element. */
export function Slot({ children, className, ...props }: HTMLAttributes<HTMLElement> & { children?: ReactNode }) {
  if (!isValidElement<HTMLAttributes<HTMLElement>>(children)) return null;
  return cloneElement(children, {
    ...props,
    ...children.props,
    className: cn(className, children.props.className),
  });
}
