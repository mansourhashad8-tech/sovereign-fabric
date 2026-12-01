import type { NextRequest } from "next/server";
import { proxy } from "@/lib/backend";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const assetId = request.nextUrl.searchParams.get("asset_id");
  const txHash = request.nextUrl.searchParams.get("tx_hash");
  if (!assetId) return Response.json({ error: "asset_id_required" }, { status: 400 });
  const query = txHash ? `?tx_hash=${encodeURIComponent(txHash)}` : "";
  return proxy(`/marketplace/asset/${encodeURIComponent(assetId)}/download${query}`);
}
