import { useBlockProps, InspectorControls } from '@wordpress/block-editor';
import { PanelBody, RangeControl, TextControl } from '@wordpress/components';
import { __ } from '@wordpress/i18n';
import BuzzScorePreview from './components/BuzzScorePreview';

const AXES = [
    { id: 'calorie',    emoji: '💥', label: 'カロリー爆弾度' },
    { id: 'taste',      emoji: '😋', label: '美味さ' },
    { id: 'easy',       emoji: '⚡', label: '手軽さ' },
    { id: 'photogenic', emoji: '📸', label: 'インスタ映え' },
    { id: 'addictive',  emoji: '🔥', label: 'やみつき度' },
    { id: 'value',      emoji: '💰', label: 'コスパ' },
];

export default function Edit( { attributes, setAttributes } ) {
    const blockProps = useBlockProps( { className: 'buzz-score-editor' } );

    return (
        <>
            <InspectorControls>
                <PanelBody title="BUZZスコア設定" initialOpen={ true }>
                    { AXES.map( ( axis ) => (
                        <RangeControl
                            key={ axis.id }
                            label={ `${ axis.emoji } ${ axis.label }` }
                            value={ attributes[ axis.id ] }
                            onChange={ ( val ) => setAttributes( { [ axis.id ]: val } ) }
                            min={ 1 }
                            max={ 10 }
                        />
                    ) ) }
                    <TextControl
                        label="総合バッジ"
                        value={ attributes.buzzRank }
                        onChange={ ( val ) => setAttributes( { buzzRank: val } ) }
                        help="例: テラ BUZZ MESHI!!!!"
                    />
                </PanelBody>
            </InspectorControls>
            <div { ...blockProps }>
                <BuzzScorePreview { ...attributes } />
            </div>
        </>
    );
}
