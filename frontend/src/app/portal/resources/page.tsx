"use client";
import { FormEvent, useMemo, useState } from "react";
import { Boxes, Minus, Plus, Search, ShoppingBag } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Paginated, Product, ProductRequest, Team } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
import { RemoteImage } from "@/components/remote-image";
export default function Resources() {
  const [q, setQ] = useState("");
  const [tab, setTab] = useState("catalog");
  const [cart, setCart] = useState<Record<number, number>>({});
  const [modal, setModal] = useState(false);
  const qc = useQueryClient();
  const products = useQuery({
    queryKey: ["products", q],
    queryFn: () =>
      api<Paginated<Product>>(`/products/?q=${encodeURIComponent(q)}`),
  });
  const requests = useQuery({
    queryKey: ["product-requests"],
    queryFn: () => api<Paginated<ProductRequest>>("/me/product-requests/"),
  });
  const teams = useQuery({
    queryKey: ["teams"],
    queryFn: () => api<Paginated<Team>>("/teams/?limit=100"),
  });
  const selected = useMemo(
    () => products.data?.data.filter((x) => cart[x.id]) || [],
    [products.data, cart],
  );
  const create = useMutation({
    mutationFn: (body: object) =>
      api("/me/product-requests/", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      setCart({});
      setModal(false);
      setTab("requests");
      void qc.invalidateQueries({ queryKey: ["product-requests"] });
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    create.mutate({
      requested_duration: fd.get("requested_duration"),
      team_id: fd.get("team_id") || null,
      justification: fd.get("justification"),
      items: selected.map((p) => ({ product_id: p.id, quantity: cart[p.id] })),
    });
  }
  return (
    <>
      <PortalTop title="Məhsullar">
        <p className="page-copy">
          Mövcud resursları seçin, səbəbi qeyd edin və root təsdiqinə göndərin.
        </p>
      </PortalTop>
      <div className="tabs" style={{ width: "fit-content", marginBottom: 22 }}>
        <button
          className={`tab ${tab === "catalog" ? "active" : ""}`}
          onClick={() => setTab("catalog")}
        >
          Kataloq
        </button>
        <button
          className={`tab ${tab === "requests" ? "active" : ""}`}
          onClick={() => setTab("requests")}
        >
          Sorğularım
        </button>
      </div>
      {tab === "catalog" ? (
        <>
          <div className="card filterbar">
            <Search />
            <input
              className="input"
              placeholder="Ad, SKU və ya i-00001..."
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <button
              className="btn btn-primary"
              disabled={!selected.length}
              onClick={() => setModal(true)}
            >
              <ShoppingBag />
              Sorğu ({selected.length})
            </button>
          </div>
          {products.error ? (
            <PageError error={products.error} />
          ) : (
            <div className="grid grid-3">
              {products.data?.data.map((p) => (
                <article className="card" key={p.id}>
                  <div className="media product-media">
                    {p.image_url ? (
                      <RemoteImage src={p.image_url} alt={p.name} />
                    ) : (
                      <Boxes size={52} />
                    )}
                  </div>
                  <div className="card-body">
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: 8,
                      }}
                    >
                      <Status value={p.availability} />
                      <code>{p.inventory_code}</code>
                    </div>
                    <h3>{p.name}</h3>
                    <p>
                      {p.category} ·{" "}
                      {p.tracking_mode === "DEVICE" ? "Cihaz" : p.unit}
                    </p>
                    <div className="quantity">
                      <button
                        aria-label="Azalt"
                        onClick={() =>
                          setCart((c) => ({
                            ...c,
                            [p.id]: Math.max(0, (c[p.id] || 0) - 1),
                          }))
                        }
                      >
                        <Minus size={16} />
                      </button>
                      <strong>{cart[p.id] || 0}</strong>
                      <button
                        aria-label="Artır"
                        disabled={p.availability === "unavailable"}
                        onClick={() =>
                          setCart((c) => ({ ...c, [p.id]: (c[p.id] || 0) + 1 }))
                        }
                      >
                        <Plus size={16} />
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      ) : requests.error ? (
        <PageError error={requests.error} />
      ) : (
        <div className="grid grid-2">
          {requests.data?.data.map((r) => (
            <article className="card panel" key={r.id}>
              <div className="panel-head">
                <strong>Sorğu #{r.id}</strong>
                <Status value={r.status} />
              </div>
              <p>
                {r.items.map((i) => `${i.name} × ${i.quantity}`).join(", ")}
              </p>
              <small className="muted">
                {r.requested_duration} ·{" "}
                {new Date(r.created_at).toLocaleDateString("az-AZ")}
              </small>
              {r.review_note && (
                <p>
                  <strong>Qeyd:</strong> {r.review_note}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
      {modal && (
        <div className="modal-backdrop">
          <form className="modal form-grid" onSubmit={submit}>
            <div className="panel-head">
              <h2>Məhsul sorğusu</h2>
              <button
                type="button"
                className="btn"
                onClick={() => setModal(false)}
              >
                Bağla
              </button>
            </div>
            <div className="field">
              <label>Müddət</label>
              <select className="input" name="requested_duration">
                <option value="SHORT">Qısamüddətli</option>
                <option value="SEMESTER">Semestr</option>
              </select>
            </div>
            <div className="field">
              <label>Komanda (istəyə bağlı)</label>
              <select className="input" name="team_id">
                <option value="">Şəxsi</option>
                {teams.data?.data
                  .filter((t) => t.is_member)
                  .map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
              </select>
            </div>
            <div className="field">
              <label>Əsaslandırma</label>
              <textarea className="input" name="justification" required />
            </div>
            <div>
              {selected.map((p) => (
                <div className="list-row" key={p.id}>
                  <strong>{p.name}</strong>
                  <span style={{ marginLeft: "auto" }}>× {cart[p.id]}</span>
                </div>
              ))}
            </div>
            {create.error && (
              <div className="error">{create.error.message}</div>
            )}
            <button className="btn btn-primary" disabled={create.isPending}>
              Root təsdiqinə göndər
            </button>
          </form>
        </div>
      )}
    </>
  );
}
