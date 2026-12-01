"use client";

import { useMemo, useState } from "react";

type Proof = {
  solver: string;
  version: string;
  status: "sat" | "unsat" | "unknown";
  scope: string;
  note: string;
  constraints: Record<string, boolean>;
};

type Asset = {
  asset_id: string;
  title: string;
  prompt: string;
  content_hash: string;
  preview: string;
  proof: Proof;
  price_eth: string;
  price_wei: string;
  beneficiary: string;
  chain_id: number;
  payment_uri: string;
  created_at: string;
  generation: { mode: string; provider: string; model?: string };
  paid: boolean;
  payment_tx: string | null;
  explorer: string | null;
};

type EthereumProvider = {
  request: (args: { method: string; params?: unknown[] }) => Promise<unknown>;
};

declare global {
  interface Window {
    ethereum?: EthereumProvider;
  }
}

const BASE_CHAIN = "0x2105";

export default function Page() {
  const [prompt, setPrompt] = useState("تحليل سوق الذهب الآن");
  const [asset, setAsset] = useState<Asset | null>(null);
  const [txHash, setTxHash] = useState("");
  const [verified, setVerified] = useState(false);
  const [download, setDownload] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const valueHex = useMemo(() => {
    if (!asset) return "0x0";
    return `0x${BigInt(asset.price_wei).toString(16)}`;
  }, [asset]);

  async function generate() {
    setBusy(true);
    setNotice("");
    setVerified(false);
    setDownload(null);
    try {
      const response = await fetch("/api/marketplace/generate", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ prompt, use_ai: true }),
      });
      const data = await response.json();
      if (!response.ok) {
        setNotice(data.detail || data.error || "generation_failed");
        setAsset(null);
        return;
      }
      setAsset(data);
    } catch {
      setNotice("backend_unavailable");
      setAsset(null);
    } finally {
      setBusy(false);
    }
  }

  async function pay() {
    if (!asset) return;
    setNotice("");
    const provider = window.ethereum;
    if (!provider) {
      setNotice("wallet_unavailable");
      return;
    }
    try {
      await provider.request({ method: "eth_requestAccounts" });
      try {
        await provider.request({
          method: "wallet_switchEthereumChain",
          params: [{ chainId: BASE_CHAIN }],
        });
      } catch {
        await provider.request({
          method: "wallet_addEthereumChain",
          params: [
            {
              chainId: BASE_CHAIN,
              chainName: "Base",
              nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
              rpcUrls: ["https://mainnet.base.org"],
              blockExplorerUrls: ["https://basescan.org"],
            },
          ],
        });
      }
      const accounts = (await provider.request({ method: "eth_accounts" })) as string[];
      const hash = await provider.request({
        method: "eth_sendTransaction",
        params: [{ from: accounts[0], to: asset.beneficiary, value: valueHex }],
      });
      if (typeof hash === "string") {
        setTxHash(hash);
        await verify(hash);
      }
    } catch {
      setNotice("payment_not_sent");
    }
  }

  async function verify(hash = txHash) {
    if (!asset || !hash) return;
    setBusy(true);
    setNotice("");
    try {
      const response = await fetch("/api/marketplace/verify", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ asset_id: asset.asset_id, tx_hash: hash }),
      });
      const data = await response.json();
      if (response.ok && data.verified) {
        setVerified(true);
        setAsset({ ...asset, paid: true, payment_tx: data.tx_hash, explorer: data.explorer });
        await fetchDownload(hash);
      } else {
        setVerified(false);
        setNotice(data.reason || "payment_not_verified");
      }
    } catch {
      setNotice("backend_unavailable");
    } finally {
      setBusy(false);
    }
  }

  async function fetchDownload(hash = txHash) {
    if (!asset) return;
    const response = await fetch(
      `/api/marketplace/download?asset_id=${encodeURIComponent(asset.asset_id)}&tx_hash=${encodeURIComponent(hash)}`,
    );
    const data = await response.json();
    if (response.ok && data.ok) setDownload(data.content);
  }

  function save() {
    if (!download || !asset) return;
    const blob = new Blob([download], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${asset.asset_id}.md`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="relative min-h-screen overflow-hidden">
      <div className="gridline pointer-events-none absolute inset-0 opacity-25" />
      <div className="relative mx-auto max-w-6xl px-5 py-8 sm:px-8 lg:py-12">
        <header className="flex flex-col gap-5 border-b border-[#273029] pb-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="mono text-[11px] uppercase tracking-[0.32em] text-[#d7ff3f]">Sovereign Asset Market</p>
            <h1 className="mt-3 max-w-2xl text-3xl font-semibold leading-tight sm:text-5xl">
              أصل معرفي واحد. دفع واحد. تسليم واحد.
            </h1>
          </div>
          <div className="mono max-w-xs text-left text-[11px] leading-5 text-[#8f948c] sm:text-right">
            <div>BASE · CHAIN 8453</div>
            <div className="break-all text-[#d9b36c]">0xe3d1c7dcd5e95b6441716b65f9c46b73e91b4d47</div>
          </div>
        </header>

        <section className="mt-8 grid gap-5 lg:grid-cols-[1.15fr_0.85fr]">
          <div className="rounded-3xl border border-[#273029] bg-[#111512]/90 p-5 shadow-2xl shadow-black/30 sm:p-7">
            <label className="mono text-[11px] uppercase tracking-[0.24em] text-[#8f948c]">الطلب</label>
            <textarea
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              rows={4}
              className="mt-3 w-full resize-none rounded-2xl border border-[#273029] bg-[#0b0d0c] px-4 py-4 text-lg leading-8 text-[#e9e4d8] outline-none transition focus:border-[#d7ff3f]"
              placeholder="اكتب الأصل المعرفي المطلوب"
            />
            <button
              onClick={generate}
              disabled={busy || !prompt.trim()}
              className="mt-3 w-full rounded-2xl bg-[#d7ff3f] px-5 py-4 text-base font-semibold text-[#0b0d0c] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy ? "جارٍ..." : "توليد الأصل"}
            </button>

            {asset && (
              <div className="mt-6 rounded-2xl border border-[#273029] bg-[#0b0d0c] p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-semibold">{asset.title}</h2>
                  <span className="mono rounded-full border border-[#d7ff3f]/40 px-3 py-1 text-[10px] uppercase tracking-[0.2em] text-[#d7ff3f]">
                    {asset.proof.solver} · {asset.proof.status}
                  </span>
                </div>
                <p className="mono mt-3 break-all text-[10px] leading-5 text-[#8f948c]">{asset.content_hash}</p>
                <p className="mt-4 whitespace-pre-wrap text-sm leading-7 text-[#c8c3b7]">{asset.preview}</p>
                <div className="mt-5 grid gap-2 border-t border-[#273029] pt-4 text-sm sm:grid-cols-2">
                  <div><span className="text-[#8f948c]">النطاق: </span>{asset.proof.scope}</div>
                  <div><span className="text-[#8f948c]">السعر: </span>{asset.price_eth} ETH</div>
                  <div><span className="text-[#8f948c]">المحرك: </span>{asset.generation.mode} / {asset.generation.provider}</div>
                  <div><span className="text-[#8f948c]">الحالة: </span>{asset.paid ? "مدفوع" : "بانتظار الدفع"}</div>
                </div>
              </div>
            )}
          </div>

          <aside className="rounded-3xl border border-[#273029] bg-[#111512]/90 p-5 shadow-2xl shadow-black/30 sm:p-7">
            <p className="mono text-[11px] uppercase tracking-[0.24em] text-[#8f948c]">التسوية</p>
            {!asset && (
              <p className="mt-4 text-sm leading-7 text-[#8f948c]">
                يُولَّد الأصل أولاً، ثم يُدفع مباشرة إلى المستفيد المقفل على Base.
              </p>
            )}
            {asset && !verified && (
              <div className="mt-4 space-y-4">
                <div className="rounded-2xl border border-[#273029] bg-[#0b0d0c] p-4">
                  <div className="text-3xl font-semibold text-[#d9b36c]">{asset.price_eth} ETH</div>
                  <div className="mono mt-2 break-all text-[10px] leading-5 text-[#8f948c]">{asset.payment_uri}</div>
                </div>
                <button
                  onClick={pay}
                  className="w-full rounded-2xl border border-[#d9b36c] px-5 py-3 font-semibold text-[#d9b36c] transition hover:bg-[#d9b36c] hover:text-[#0b0d0c]"
                >
                  الدفع من المحفظة
                </button>
                <input
                  value={txHash}
                  onChange={(event) => setTxHash(event.target.value)}
                  className="mono w-full rounded-xl border border-[#273029] bg-[#0b0d0c] px-3 py-3 text-[11px] text-[#e9e4d8] outline-none focus:border-[#d7ff3f]"
                  placeholder="0x… tx hash"
                />
                <button
                  onClick={() => verify()}
                  disabled={busy || !txHash}
                  className="w-full rounded-2xl bg-[#e9e4d8] px-5 py-3 font-semibold text-[#0b0d0c] disabled:opacity-40"
                >
                  تحقق من الدفع
                </button>
              </div>
            )}
            {verified && asset && (
              <div className="mt-4 space-y-4">
                <div className="rounded-2xl border border-[#d7ff3f]/40 bg-[#d7ff3f]/10 p-4">
                  <div className="text-lg font-semibold text-[#d7ff3f]">تم استلام {asset.price_eth} ETH</div>
                  <div className="mono mt-2 break-all text-[10px] text-[#c8c3b7]">{asset.payment_tx}</div>
                  {asset.explorer && (
                    <a className="mono mt-2 inline-block text-[10px] text-[#d9b36c] underline" href={asset.explorer} target="_blank" rel="noreferrer">
                      عرض المعاملة
                    </a>
                  )}
                </div>
                <button onClick={save} disabled={!download} className="w-full rounded-2xl bg-[#d7ff3f] px-5 py-3 font-semibold text-[#0b0d0c] disabled:opacity-40">
                  تنزيل الأصل
                </button>
              </div>
            )}
            {notice && <p className="mono mt-4 break-all text-[10px] leading-5 text-[#d9b36c]">{notice}</p>}
            <p className="mt-6 border-t border-[#273029] pt-4 text-[10px] leading-5 text-[#8f948c]">
              أصل بحثي مُثبت البنية، وليس نصيحة مالية أو وعد عائد.
            </p>
          </aside>
        </section>
      </div>
    </main>
  );
}
