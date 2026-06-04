/**
 * BUZZスコアウィジェットの共通表示コンポーネント（エディタ・フロントエンド共用）。
 * Chart.js のレーダーチャートはフロントエンド側 view.js で描画し、
 * ここではバーUI + バッジのみSSR/エディタ表示用として実装する。
 */

const AXES = [
    { id: 'calorie',    emoji: '💥', label: 'カロリー爆弾度' },
    { id: 'taste',      emoji: '😋', label: '美味さ' },
    { id: 'easy',       emoji: '⚡', label: '手軽さ' },
    { id: 'photogenic', emoji: '📸', label: 'インスタ映え' },
    { id: 'addictive',  emoji: '🔥', label: 'やみつき度' },
    { id: 'value',      emoji: '💰', label: 'コスパ' },
];

const TIER_CONFIG = {
    テラ:     { min: 9, color: '#FF2D7B', label: 'テラ' },
    ギガ:     { min: 7, color: '#FFD23F', label: 'ギガ' },
    メガ:     { min: 4, color: '#FF6B35', label: 'メガ' },
    ノーマル: { min: 0, color: '#9B9B9B', label: 'ノーマル' },
};

function scoreToTier( score ) {
    if ( score >= 9 ) return TIER_CONFIG.テラ;
    if ( score >= 7 ) return TIER_CONFIG.ギガ;
    if ( score >= 4 ) return TIER_CONFIG.メガ;
    return TIER_CONFIG.ノーマル;
}

function getRankClass( buzzRank ) {
    if ( buzzRank.includes( 'テラ' ) ) return 'buzz-rank--tera';
    if ( buzzRank.includes( 'ギガ' ) ) return 'buzz-rank--giga';
    if ( buzzRank.includes( 'メガ' ) ) return 'buzz-rank--mega';
    return 'buzz-rank--normal';
}

export default function BuzzScorePreview( {
    calorie, taste, easy, photogenic, addictive, value, buzzRank
} ) {
    const scores = { calorie, taste, easy, photogenic, addictive, value };

    return (
        <div className="buzz-score-widget">
            <div className="buzz-score-header">
                <span className="buzz-score-title">🔥 BUZZ SCORE</span>
            </div>

            {/* レーダーチャート描画エリア（view.js の Chart.js が上書き） */}
            <canvas
                className="buzz-radar-chart"
                data-scores={ JSON.stringify( scores ) }
                width="280"
                height="200"
            />

            {/* バー表示 */}
            <div className="buzz-bars">
                { AXES.map( ( axis ) => {
                    const score = scores[ axis.id ] ?? 5;
                    const tier = scoreToTier( score );
                    return (
                        <div key={ axis.id } className="buzz-bar-row">
                            <span className="buzz-bar-label">
                                { axis.emoji } { axis.label }
                            </span>
                            <span
                                className="buzz-bar-tier"
                                style={ { color: tier.color } }
                            >
                                [{ tier.label }]
                            </span>
                            <div className="buzz-bar-track">
                                <div
                                    className="buzz-bar-fill"
                                    style={ {
                                        width: `${ score * 10 }%`,
                                        background: tier.color,
                                    } }
                                />
                            </div>
                            <span className="buzz-bar-score">{ score }</span>
                        </div>
                    );
                } ) }
            </div>

            {/* 総合バッジ */}
            <div className={ `buzz-rank-badge ${ getRankClass( buzzRank ) }` }>
                { buzzRank }
            </div>
        </div>
    );
}
