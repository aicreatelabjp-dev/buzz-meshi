import { useBlockProps } from '@wordpress/block-editor';
import BuzzScorePreview from './components/BuzzScorePreview';

export default function save( { attributes } ) {
    const { calorie, taste, easy, photogenic, addictive, value, buzzRank } = attributes;
    const blockProps = useBlockProps.save();

    return (
        <div { ...blockProps }>
            <BuzzScorePreview
                calorie={ calorie }
                taste={ taste }
                easy={ easy }
                photogenic={ photogenic }
                addictive={ addictive }
                value={ value }
                buzzRank={ buzzRank }
            />
        </div>
    );
}
