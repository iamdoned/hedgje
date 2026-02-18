interface StockItem {
    code: string;
    name: string;
}

interface FavoritesProps {
    items: StockItem[];
    onSelect: (code: string, name: string) => void;
    onRemove: (code: string) => void;
    activeCode: string;
}

const Favorites: React.FC<FavoritesProps> = ({ items, onSelect, onRemove, activeCode }) => {
    if (items.length === 0) return null;

    return (
        <div className="favorites-bar">
            {items.map((item) => (
                <div
                    key={item.code}
                    className={`fav-chip ${item.code === activeCode ? 'active' : ''}`}
                    onClick={() => onSelect(item.code, item.name)}
                >
                    <span className="fav-chip-name">{item.name}</span>
                    <button
                        className="fav-chip-remove"
                        onClick={(e) => {
                            e.stopPropagation();
                            onRemove(item.code);
                        }}
                    >
                        ✕
                    </button>
                </div>
            ))}
        </div>
    );
};

export default Favorites;
