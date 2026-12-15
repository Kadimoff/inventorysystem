"use client";

import Link from "next/link";
import { ArrowRight, LogIn } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/components/providers";
import { Status } from "@/components/status";
import { api } from "@/lib/api";
import { daysUntil, deadlineLabel, formatDate, formatShortDate } from "@/lib/format";
import type { Paginated, Program } from "@/lib/types";

/** The public serializer also sends the programme period. */
export type PublicProgram = Program & {
  start_date?: string | null;
  end_date?: string | null;
};

/** Admission state as the student reads it: open, closed by date, or finished. */
export function ProgramState({ program }: { program: PublicProgram }) {
  if (program.application_open) {
    return (
      <span className="tag" data-tone="live">
        Qəbul açıqdır
      </span>
    );
  }
  if (program.status === "active") {
    return (
      <span className="tag" data-tone="stop">
        Qəbul bitib
      </span>
    );
  }
  return <Status value={program.status} />;
}

export function isUrgent(program: PublicProgram) {
  const days = daysUntil(program.application_deadline);
  return program.application_open && days !== null && days <= 7;
}

/** "14 yanvar 2027 · 28 gün qalıb", madder when a week or less is left. */
export function Deadline({
  program,
  short = false,
}: {
  program: PublicProgram;
  short?: boolean;
}) {
  if (!program.application_deadline) {
    return <span className="pub-deadline">Son tarix yoxdur</span>;
  }
  const date = short
    ? formatShortDate(program.application_deadline)
    : formatDate(program.application_deadline);
  return (
    <span
      className="pub-deadline"
      data-urgent={isUrgent(program) ? "true" : undefined}
    >
      <time className="num" dateTime={program.application_deadline}>
        {date}
      </time>
      {program.application_open ? (
        <span className="pub-deadline-left">
          {deadlineLabel(program.application_deadline)}
        </span>
      ) : null}
    </span>
  );
}

export function programPeriod(program: PublicProgram) {
  if (!program.start_date && !program.end_date) return "";
  if (program.start_date && program.end_date) {
    return `${formatDate(program.start_date)} – ${formatDate(program.end_date)}`;
  }
  return program.start_date
    ? `${formatDate(program.start_date)} başlayır`
    : `${formatDate(program.end_date)} bitir`;
}

/**
 * The primary action for a programme, decided by who is reading:
 * guest → register (plus login), pending → pending page,
 * approved → the portal apply flow, or their existing application.
 */
export function ApplyAction({
  program,
  large = false,
  withNote = true,
  withLogin = true,
}: {
  program: PublicProgram;
  large?: boolean;
  withNote?: boolean;
  /** guests also get a "Daxil ol" button next to "Müraciət et" */
  withLogin?: boolean;
}) {
  const { user } = useAuth();
  const approved = user?.account_status === "approved";
  const own = useQuery({
    queryKey: ["public-program-own"],
    queryFn: () => api<Paginated<Program>>("/programs/?limit=100"),
    enabled: approved,
    staleTime: 60_000,
  });
  const mine = own.data?.data.find((row) => row.slug === program.slug);
  const size = large ? " btn-lg" : "";

  if (approved && mine?.own_application_id) {
    return (
      <div className="pub-apply">
        <div className="pub-actions">
          <Link
            className={`btn btn-primary${size}`}
            href={`/portal/programs/applications/${mine.own_application_id}`}
          >
            Müraciətimə bax <ArrowRight size={18} aria-hidden="true" />
          </Link>
          {mine.own_application_status ? (
            <Status value={mine.own_application_status} />
          ) : null}
        </div>
        {withNote ? (
          <p className="pub-note">
            Bu proqrama artıq müraciətiniz var. Vəziyyəti və ofisin cavabı
            kabinetdə görünür.
          </p>
        ) : null}
      </div>
    );
  }

  if (!program.application_open) {
    return withNote ? (
      <p className="pub-note">
        Bu proqrama qəbul bağlanıb. Yeni qəbul elan olunanda Proqramlar və
        Elanlar bölmələrində görünəcək.
      </p>
    ) : null;
  }

  if (approved) {
    return (
      <div className="pub-apply">
        <div className="pub-actions">
          <Link className={`btn btn-primary${size}`} href="/portal/programs">
            Müraciət et <ArrowRight size={18} aria-hidden="true" />
          </Link>
        </div>
        {withNote ? (
          <p className="pub-note">
            Müraciət kabinetdə qaralama kimi açılır; göndərənə qədər
            dəyişə bilərsiniz.
          </p>
        ) : null}
      </div>
    );
  }

  if (user) {
    const rejected = user.account_status === "rejected";
    return (
      <div className="pub-apply">
        <div className="pub-actions">
          <Link className={`btn${size}`} href="/portal/pending">
            {rejected ? "Hesab təsdiqlənməyib" : "Hesab təsdiq gözləyir"}
          </Link>
        </div>
        {withNote ? (
          <p className="pub-note">
            {rejected
              ? "Hesabınız təsdiqlənmədiyi üçün müraciət göndərə bilməzsiniz. Ətraflı məlumat hesab səhifəsindədir."
              : "Ofis hesabınızı təsdiqləyəndən sonra bu proqrama müraciət edə bilərsiniz."}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="pub-apply">
      <div className="pub-actions">
        <Link className={`btn btn-primary${size}`} href="/register">
          Müraciət et <ArrowRight size={18} aria-hidden="true" />
        </Link>
        {withLogin ? (
          <Link className={`btn${size}`} href="/login">
            <LogIn size={18} aria-hidden="true" /> Daxil ol
          </Link>
        ) : null}
      </div>
      {withNote ? (
        <p className="pub-note">
          Müraciət tələbə hesabı ilə göndərilir. Hesabınız yoxdursa,
          qeydiyyatdan keçin; ofis hesabı təsdiqləyəndən sonra müraciət edə
          bilərsiniz.
        </p>
      ) : null}
    </div>
  );
}
