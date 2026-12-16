"use client";

import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError } from "@/components/status";
import {
  fromProgramApplication,
  RecordTable,
} from "../_parts/application-table";
import {
  ClosedProgramLedger,
  OpenProgramLedger,
  type ProgramRow,
} from "../_parts/program-ledger";
import {
  useProgramApplications,
  usePrograms,
  useStartProgramApplication,
} from "../_parts/queries";
import { errorText, Section } from "../_parts/ui";

export default function ProgramsPage() {
  const programs = usePrograms();
  const apps = useProgramApplications();
  const start = useStartProgramApplication();
  const rows = (programs.data?.data ?? []) as ProgramRow[];
  const open = rows.filter((program) => program.application_open);
  const other = rows.filter((program) => !program.application_open);
  const myApps = (apps.data?.data ?? []).map(fromProgramApplication);

  return (
    <div className="portal-page">
      <PortalTop title="Proqramlar">
        Universitetin inkubasiya proqramları. Müraciəti qaralama kimi başlayın,
        son tarixə qədər tamamlayıb göndərin.
      </PortalTop>

      <Section id="open" title="Qəbulu açıq proqramlar" count={programs.isPending ? undefined : open.length}>
        {programs.isPending ? (
          <LoadingRows rows={3} />
        ) : programs.error ? (
          <PageError error={programs.error} onRetry={() => void programs.refetch()} />
        ) : open.length ? (
          <OpenProgramLedger programs={open} start={start} detail />
        ) : (
          <p className="p-calm">
            Hazırda qəbulu açıq proqram yoxdur. Yeni proqram elan olunanda
            bildiriş alacaqsınız.
          </p>
        )}
        {start.isError ? (
          <p className="field-error" role="alert">
            {errorText(start.error)}
          </p>
        ) : null}
      </Section>

      <Section id="mine" title="Proqram müraciətlərim" count={apps.isPending ? undefined : myApps.length}>
        {apps.isPending ? (
          <LoadingRows rows={2} />
        ) : apps.error ? (
          <PageError error={apps.error} onRetry={() => void apps.refetch()} />
        ) : myApps.length ? (
          <RecordTable rows={myApps} showReference={false} />
        ) : (
          <p className="p-calm">
            Hələ proqrama müraciət etməmisiniz. Yuxarıdakı proqramlardan birini
            seçib “Müraciət et” düyməsini basın.
          </p>
        )}
      </Section>

      {other.length ? (
        <Section id="other" title="Digər proqramlar" count={other.length}>
          <ClosedProgramLedger programs={other} />
        </Section>
      ) : null}
    </div>
  );
}
