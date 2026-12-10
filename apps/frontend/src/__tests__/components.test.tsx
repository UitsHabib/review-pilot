import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Header } from '../components/Header';


describe('Header Component', () => {
  it('renders header with title', () => {
    render(<Header />);
    const titleElement = screen.getByText(/ReviewPilot/i);
    expect(titleElement).toBeDefined();
  });

  it('renders header without crashing', () => {
    const { container } = render(<Header />);
    expect(container).toBeDefined();
    expect(container.querySelector('header')).toBeDefined();
  });
});
