"use client";

import { FormEvent, useDeferredValue, useState } from "react";
import { Minus, Plus, Search, Send, X } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  Paginated,
  Product,
  ProductRequest,
  RequestedDuration,
} from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { KnotTrack } from "@/components/ui/knot-track";
import { RemoteImage } from "@/components/remote-image";
import { formatShortDate } from "@/lib/format";
import { useMe, useApproved } from "../_parts/queries";
import {
  apiFieldErrors,
  describedBy,
  Field,
  FormError,
  Notice,
  Section,
} from "../_parts/ui";

const DURATIONS: Array<{ value: RequestedDuration; label: string; hint: string }> = [
  { value: "short", label: "Qısa müddət", hint: "1–4 həftə" },
  { value: "semester", label: "Tam semestr", hint: "semestrin sonuna qədər" },
];
const DURATION_LABEL: Record<string, string> = {
  short: "Qısa müddət (1–4 həftə)",
  semester: "Tam semestr",
};

/** QA-004: tracking_mode is lowercase ("device" | "stock"). */
function kindOf(product: Product) {
  return product.tracking_mode?.toLowerCase() === "device"
    ? "Cihaz"
    : product.unit || "Stok məhsulu";
}

type Cart = Record<number, { product: Product; qty: number }>;

const ROUTE: Array<[string, string]> = [
  ["Seçin", "Kataloqdan cihaz və ya materialı miqdarı ilə seçin."],
  ["Əsaslandırın", "Müddəti və nə üçün lazım olduğunu yazıb göndərin."],
  ["Ofis baxır", "Sorğunun mərhələsi “Sorğularım” bölməsində və bildirişlərdə görünür."],
  ["Təhvil", "Təsdiqlənəndə təhvil üçün sizinlə əlaqə saxlanılır."],
];

export default function ResourcesPage() {
  const approved = useApproved();
  const qc = useQueryClient();
  const me = useMe();
  const [tab, setTab] = useState<"catalog" | "requests">("catalog");
  const [q, setQ] = useState("");
  const search = useDeferredValue(q.trim());
  const [cart, setCart] = useState<Cart>({});
  const [duration, setDuration] = useState<RequestedDuration>("short");
  const [teamId, setTeamId] = useState("");
  const [justification, setJustification] = useState("");
  const [sentId, setSentId] = useState<number | null>(null);

  const products = useQuery({
    enabled: approved,
    queryKey: ["products", search],
    queryFn: () =>
      api<Paginated<Product>>(
        `/products/?limit=100${search ? `&q=${encodeURIComponent(search)}` : ""}`,
      ),
    placeholderData: (previous) => previous,
  });
  const requests = useQuery({
    enabled: approved,
    queryKey: ["product-requests"],
    queryFn: () => api<Paginated<ProductRequest>>("/me/product-requests/?limit=100"),
  });

  const create = useMutation({
    mutationFn: () =>
      api<{ data: ProductRequest }>("/me/product-requests/", {
        method: "POST",
        body: JSON.stringify({
          requested_duration: duration,
          team_id: teamId ? Number(teamId) : null,
          justification: justification.trim(),
          items: Object.values(cart).map(({ product, qty }) => ({
            product_id: product.id,
            quantity: qty,
          })),
        }),
      }),
    onSuccess: (result) => {
      setCart({});
      setJustification("");
      setSentId(result.data.id);
      setTab("requests");
      void qc.invalidateQueries({ queryKey: ["product-requests"] });
    },
  });
  const fieldErrors = apiFieldErrors(create.error);

  const picked = Object.values(cart);
  const pickedCount = picked.reduce((sum, item) => sum + item.qty, 0);
  const teams = me.data?.teams ?? [];
  const requestRows = requests.data?.data ?? [];

  function change(product: Product, delta: number) {
    setCart((current) => {
      const qty = Math.max(0, (current[product.id]?.qty || 0) + delta);
      const next = { ...current };
      if (qty === 0) delete next[product.id];
      else next[product.id] = { product, qty };
      return next;
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!picked.length || !justification.trim()) return;
    create.mutate();
  }

  return (
    <div className="portal-page">
      <PortalTop title="Avadanlıq sorğuları">
        Ofisin inventarından cihaz və material seçin, nə üçün lazım olduğunu
        yazın; sorğu təsdiqlənəndə təhvil üçün əlaqə saxlanılacaq.
      </PortalTop>

      <div className="tabs" role="tablist" aria-label="Avadanlıq bölmələri">
        <button
          type="button"
          role="tab"
          id="tab-catalog"
          aria-controls="panel-catalog"
          aria-selected={tab === "catalog"}
          className="tab"
          onClick={() => setTab("catalog")}
        >
          Kataloq
          {pickedCount ? <span className="tab-count">{pickedCount} seçilib</span> : null}
        </button>
        <button
          type="button"
          role="tab"
          id="tab-requests"
          aria-controls="panel-requests"
          aria-selected={tab === "requests"}
          className="tab"
          onClick={() => setTab("requests")}
        >
          Sorğularım
          {requests.data ? (
            <span className="tab-count">{requests.data.meta.total}</span>
          ) : null}
        </button>
      </div>

      {tab === "catalog" ? (
        <div id="panel-catalog" role="tabpanel" aria-labelledby="tab-catalog" className="p-split">
          <div className="p-col">
            <div className="stack">
              <div className="search">
                <Search size={18} aria-hidden="true" />
                <label htmlFor="product-search" className="sr-only">
                  Kataloqda axtar
                </label>
                <input
                  id="product-search"
                  className="input"
                  type="search"
                  placeholder="Ad, SKU və ya inventar kodu (i-00001)"
                  value={q}
                  onChange={(event) => setQ(event.target.value)}
                />
              </div>
              {picked.length ? (
                <a className="link-arrow show-sm" href="#request">
                  {pickedCount} ədəd seçilib — sorğuya keç
                </a>
              ) : null}
            </div>
            {products.isPending ? (
              <LoadingRows rows={4} />
            ) : products.error ? (
              <PageError error={products.error} onRetry={() => void products.refetch()} />
            ) : products.data?.data.length ? (
              <div className="catalog-table">
                <div className="ledger-head" aria-hidden="true">
                  <span>Kod</span>
                  <span>Məhsul</span>
                  <span>Mövcudluq</span>
                  <span>Miqdar</span>
                </div>
                <ul className="ledger" aria-busy={products.isFetching}>
                  {products.data.data.map((product) => {
                    const qty = cart[product.id]?.qty || 0;
                    const unavailable = product.availability === "unavailable";
                    return (
                      <li
                        className="ledger-row"
                        key={product.id}
                        data-picked={qty > 0}
                      >
                        <span className="c-code ledger-key">{product.inventory_code}</span>
                        <span className="c-name product-name">
                          {product.image_url ? (
                            <span className="product-thumb">
                              <RemoteImage src={product.image_url} alt="" />
                            </span>
                          ) : null}
                          <span>
                            <span className="row-title">{product.name}</span>
                            <span className="row-sub">
                              {[product.category, kindOf(product)].filter(Boolean).join(" · ")}
                            </span>
                          </span>
                        </span>
                        <span className="c-avail">
                          <Status value={product.availability} />
                        </span>
                        <span className="c-qty">
                          <span className="qty" data-active={qty > 0}>
                            <button
                              type="button"
                              aria-label={`${product.name}: azalt`}
                              disabled={qty === 0}
                              onClick={() => change(product, -1)}
                            >
                              <Minus size={16} aria-hidden="true" />
                            </button>
                            <output aria-live="polite" aria-label={`${product.name}: seçilən miqdar`}>
                              {qty}
                            </output>
                            <button
                              type="button"
                              aria-label={`${product.name}: artır`}
                              disabled={unavailable}
                              onClick={() => change(product, 1)}
                            >
                              <Plus size={16} aria-hidden="true" />
                            </button>
                          </span>
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ) : (
              <p className="p-calm">
                {search
                  ? `“${search}” üzrə məhsul tapılmadı.`
                  : "Kataloqda hələ məhsul yoxdur."}
              </p>
            )}
          </div>

          <aside className="p-aside-sticky" id="request" aria-labelledby="request-sheet-title">
            <Section id="request-sheet" title="Sorğu">
              {picked.length ? (
                <form className="form" onSubmit={submit} noValidate>
                  <ul className="cart" aria-label="Seçilmiş məhsullar">
                    {picked.map(({ product, qty }) => (
                      <li key={product.id}>
                        <span>
                          <span className="row-title">{product.name}</span>
                          <span className="row-sub num">
                            {product.inventory_code} · {qty} {product.unit || "ədəd"}
                          </span>
                        </span>
                        <button
                          type="button"
                          className="btn btn-quiet btn-sm"
                          aria-label={`${product.name}: sorğudan çıxar`}
                          onClick={() => change(product, -qty)}
                        >
                          <X size={16} aria-hidden="true" />
                        </button>
                      </li>
                    ))}
                  </ul>

                  <fieldset className="field" style={{ border: 0, margin: 0, padding: 0 }}>
                    <legend className="field-label">Müddət</legend>
                    {DURATIONS.map((item) => (
                      <label className="radio-row" key={item.value}>
                        <input
                          type="radio"
                          className="knot-radio"
                          name="requested_duration"
                          value={item.value}
                          checked={duration === item.value}
                          onChange={() => setDuration(item.value)}
                        />
                        <span>
                          <span className="row-title">{item.label}</span>
                          <span className="row-sub">{item.hint}</span>
                        </span>
                      </label>
                    ))}
                    {fieldErrors.requested_duration ? (
                      <p className="field-error">{fieldErrors.requested_duration}</p>
                    ) : null}
                  </fieldset>

                  <Field
                    id="team"
                    label="Komanda"
                    optional
                    error={fieldErrors.team_id}
                  >
                    <select
                      id="team"
                      className="select"
                      value={teamId}
                      disabled={!teams.length}
                      onChange={(event) => setTeamId(event.target.value)}
                    >
                      <option value="">Şəxsi sorğu</option>
                      {teams.map((team) => (
                        <option key={team.id} value={String(team.id)}>
                          {team.name}
                        </option>
                      ))}
                    </select>
                  </Field>

                  <Field
                    id="justification"
                    label="Nə üçün lazımdır"
                    hint="Layihəni və avadanlıqdan necə istifadə edəcəyinizi qısa yazın."
                    error={fieldErrors.justification}
                  >
                    <textarea
                      id="justification"
                      className="textarea"
                      rows={4}
                      required
                      value={justification}
                      onChange={(event) => setJustification(event.target.value)}
                      aria-describedby={describedBy(
                        "justification",
                        true,
                        fieldErrors.justification,
                      )}
                    />
                  </Field>

                  {create.isError ? <FormError error={create.error} /> : null}
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={create.isPending || !justification.trim()}
                  >
                    <Send size={18} aria-hidden="true" />
                    {create.isPending ? "Göndərilir…" : "Sorğunu göndər"}
                  </button>
                </form>
              ) : (
                <>
                  <p className="p-calm">
                    Kataloqdan məhsul seçin — seçdikləriniz burada toplanacaq.
                  </p>
                  <ol className="legend" aria-label="Sorğunun yolu">
                    {ROUTE.map(([label, text], index) => (
                      <li key={label}>
                        <span className="q-num">{index + 1}</span>
                        <span>
                          <strong>{label}</strong>
                          <span className="row-sub">{text}</span>
                        </span>
                      </li>
                    ))}
                  </ol>
                </>
              )}
            </Section>
          </aside>
        </div>
      ) : (
        <div id="panel-requests" role="tabpanel" aria-labelledby="tab-requests" className="stack">
          {sentId ? (
            <Notice tone="done" title={`Sorğu #${sentId} göndərildi`} live>
              Ofis sorğuya baxdıqdan sonra nəticə burada və bildirişlərdə
              görünəcək.
            </Notice>
          ) : null}
          {requests.isPending ? (
            <LoadingRows rows={3} />
          ) : requests.error ? (
            <PageError error={requests.error} onRetry={() => void requests.refetch()} />
          ) : requestRows.length ? (
            <div className="req-table">
              <div className="ledger-head" aria-hidden="true">
                <span>Sorğu</span>
                <span>Məhsullar</span>
                <span>Mərhələ</span>
                <span>Status</span>
                <span className="t-end">Tarix</span>
              </div>
              <ul className="ledger">
                {requestRows.map((row) => (
                  <li className="ledger-row" key={row.id}>
                    <span className="c-ref ledger-key">#{row.id}</span>
                    <span className="c-title">
                      <span className="row-title">
                        {row.items.map((item) => `${item.name} × ${item.quantity}`).join(", ")}
                      </span>
                      <span className="row-sub">
                        {DURATION_LABEL[row.requested_duration?.toLowerCase()] ||
                          row.requested_duration}
                        {row.team ? ` · ${row.team.name}` : " · şəxsi"}
                      </span>
                      {row.review_note ? (
                        <span className="row-sub">
                          <strong>Ofisin qeydi:</strong> {row.review_note}
                        </span>
                      ) : null}
                    </span>
                    <span className="c-track">
                      <KnotTrack status={row.status} compact />
                    </span>
                    <span className="c-status">
                      <Status value={row.status} />
                    </span>
                    <span className="c-date row-date t-end">
                      {formatShortDate(row.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="p-calm">
              Hələ avadanlıq sorğusu göndərməmisiniz. Kataloqdan məhsul seçib
              sorğu yarada bilərsiniz.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
