import type { ReactNode } from 'react';
import { Link } from 'react-router';

import { CommandButton } from '@/components/ui/command-button';

const PREVIOUS = 'Pagina precedente';
const NEXT = 'Pagina successiva';
const LINK = 'text-blue-800 hover:underline';

type PageFrameProps = {
  readonly page: number;
  readonly previous: ReactNode;
  readonly next: ReactNode;
  readonly className?: string;
};

const PageFrame = ({ page, previous, next, className = '' }: PageFrameProps) => (
  <nav aria-label="Pagine" className={`flex items-center justify-between gap-2 ${className}`}>
    {previous}
    <span className="text-sm text-slate-600">Pagina {page}</span>
    {next}
  </nav>
);

type PaginationProps = {
  readonly page: number;
  readonly hasNext: boolean;
  readonly hrefOf: (page: number) => string;
};

/** The pages the API divides a list into: the API alone says whether a next page exists. */
export const Pagination = ({ page, hasNext, hrefOf }: PaginationProps) => (
  <PageFrame
    page={page}
    className="mt-4 text-sm"
    previous={
      page > 1 ? (
        <Link to={hrefOf(page - 1)} className={LINK}>
          {PREVIOUS}
        </Link>
      ) : (
        <span />
      )
    }
    next={
      hasNext ? (
        <Link to={hrefOf(page + 1)} className={LINK}>
          {NEXT}
        </Link>
      ) : (
        <span />
      )
    }
  />
);

type ButtonPaginationProps = {
  readonly page: number;
  readonly hasNext: boolean;
  readonly choose: (page: number) => void;
};

/** The pages of a list inside a view of the page, which its address does not follow. */
export const ButtonPagination = ({ page, hasNext, choose }: ButtonPaginationProps) => (
  <PageFrame
    page={page}
    previous={
      <CommandButton tone="secondary" onClick={() => choose(page - 1)} disabled={page === 1}>
        {PREVIOUS}
      </CommandButton>
    }
    next={
      <CommandButton tone="secondary" onClick={() => choose(page + 1)} disabled={!hasNext}>
        {NEXT}
      </CommandButton>
    }
  />
);
