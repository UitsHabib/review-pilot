import { Header } from './Header';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 pb-16 pt-8 sm:px-8">
        <ReviewTicketList />
      </main>
    </div>
  );
}
