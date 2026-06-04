/**
 * フロントエンド用スクリプト。
 * DOM が読み込まれた後、canvas 要素に Chart.js レーダーチャートを描画する。
 * CDN からの Chart.js 読み込みは functions.php で行う。
 */

document.addEventListener( 'DOMContentLoaded', () => {
    const canvases = document.querySelectorAll( '.buzz-radar-chart' );

    canvases.forEach( ( canvas ) => {
        const raw = canvas.dataset.scores;
        if ( ! raw ) return;

        let scores;
        try {
            scores = JSON.parse( raw );
        } catch {
            return;
        }

        const labels = [
            '💥 カロリー', '😋 美味さ', '⚡ 手軽さ',
            '📸 インスタ映え', '🔥 やみつき', '💰 コスパ',
        ];
        const data = [
            scores.calorie, scores.taste, scores.easy,
            scores.photogenic, scores.addictive, scores.value,
        ];

        /* global Chart */
        new Chart( canvas, {
            type: 'radar',
            data: {
                labels,
                datasets: [ {
                    data,
                    backgroundColor: 'rgba(255, 107, 53, 0.2)',
                    borderColor: '#FF6B35',
                    borderWidth: 2,
                    pointBackgroundColor: data.map( ( v ) => {
                        if ( v >= 9 ) return '#FF2D7B';
                        if ( v >= 7 ) return '#FFD23F';
                        if ( v >= 4 ) return '#FF6B35';
                        return '#9B9B9B';
                    } ),
                    pointRadius: 5,
                    pointHoverRadius: 7,
                } ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                scales: {
                    r: {
                        min: 0,
                        max: 10,
                        ticks: {
                            stepSize: 2,
                            color: '#9B9B9B',
                            backdropColor: 'transparent',
                            font: { size: 10 },
                        },
                        grid: { color: 'rgba(155,155,155,0.2)' },
                        angleLines: { color: 'rgba(155,155,155,0.3)' },
                        pointLabels: {
                            color: '#F5F5F0',
                            font: { size: 11, weight: 'bold' },
                        },
                    },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: ( ctx ) => {
                                const v = ctx.raw;
                                const tier = v >= 9 ? 'テラ' : v >= 7 ? 'ギガ' : v >= 4 ? 'メガ' : 'ノーマル';
                                return ` ${ v }/10 [${ tier }]`;
                            },
                        },
                    },
                },
            },
        } );
    } );
} );
