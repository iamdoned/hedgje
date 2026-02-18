import { useState, useRef, useEffect } from 'react';

interface StockItem {
    code: string;
    name: string;
    market?: string;
    type?: string;
}

interface SearchBarProps {
    onSelect: (code: string, name: string) => void;
    onToggleFavorite: (code: string, name: string) => void;
    favorites: StockItem[];
}

const SearchBar: React.FC<SearchBarProps> = ({ onSelect, onToggleFavorite, favorites }) => {
    const [query, setQuery] = useState('');
    const [results, setResults] = useState<StockItem[]>([]);
    const [isOpen, setIsOpen] = useState(false);
    const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const containerRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const handleClickOutside = (e: MouseEvent) => {
            if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
                setIsOpen(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    const handleSearch = (value: string) => {
        setQuery(value);
        if (debounceRef.current) clearTimeout(debounceRef.current);

        if (!value.trim()) {
            setResults([]);
            setIsOpen(false);
            return;
        }

        debounceRef.current = setTimeout(() => {
            fetch(`http://localhost:8000/api/search?q=${encodeURIComponent(value)}`)
                .then(res => res.json())
                .then((data: StockItem[]) => {
                    setResults(data);
                    setIsOpen(true);
                })
                .catch(err => console.error('검색 실패:', err));
        }, 300);
    };

    const isFavorite = (code: string) => favorites.some(f => f.code === code);

    const handleSelect = (stock: StockItem) => {
        onSelect(stock.code, stock.name);
        setQuery('');
        setResults([]);
        setIsOpen(false);
    };

    return (
        <div className="search-container" ref={containerRef}>
            <div className="search-input-wrapper">
                <span className="search-icon">🔍</span>
                <input
                    type="text"
                    className="search-input"
                    placeholder="종목명 또는 코드 검색..."
                    value={query}
                    onChange={(e) => handleSearch(e.target.value)}
                    onFocus={() => results.length > 0 && setIsOpen(true)}
                />
            </div>
            {isOpen && results.length > 0 && (
                <ul className="search-dropdown">
                    {results.map((stock) => (
                        <li key={`${stock.code}-${stock.market}`} className="search-item">
                            <button className="search-item-btn" onClick={() => handleSelect(stock)}>
                                {stock.market && <span className={`search-market badge-${stock.market === '채권' ? 'bond' : stock.type === 'stock' ? 'stock' : 'other'}`}>{stock.market}</span>}
                                <span className="search-code">{stock.code}</span>
                                <span className="search-name">{stock.name}</span>
                            </button>
                            <button
                                className={`fav-toggle-btn ${isFavorite(stock.code) ? 'active' : ''}`}
                                onClick={(e) => {
                                    e.stopPropagation();
                                    onToggleFavorite(stock.code, stock.name);
                                }}
                            >
                                {isFavorite(stock.code) ? '★' : '☆'}
                            </button>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
};

export default SearchBar;
