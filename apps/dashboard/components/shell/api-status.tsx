import { getHealth } from "@/lib/api/server";
import { cn } from "@/lib/utils";

export async function ApiStatus() {
  const health = await getHealth();
  const online = health?.status === "ok";
  return (
    <p className="flex items-center gap-2 text-xs text-sage">
      <span aria-hidden className={cn("size-2 rounded-full", online ? "bg-risk-low" : "bg-risk-extreme")} />
      {online ? `API online · model v${health.model_version}` : "API offline"}
    </p>
  );
}
